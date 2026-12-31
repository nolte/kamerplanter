# Spezifikation: REQ-042 - Modulare Feature-Sichtbarkeit (persönliche Modul-Auswahl)

```yaml
ID: REQ-042
Titel: Persönliche Modul- und Feature-Sichtbarkeit
Kategorie: Benutzerführung
Fokus: Beides (Frontend-Schwerpunkt, additive Backend-Erweiterung)
Technologie: React, TypeScript, MUI, Redux Toolkit, FastAPI, ArangoDB
Status: Entwurf
Version: 1.7 (Widgets einer Dashboard-Vorlage unabhängig von der Erfahrungsstufe, F-53); 1.6 (Katalog § 1.3 vollständig an `moduleCatalog.ts` angeglichen, Guard)
Abhängigkeit: REQ-020 (UserPreference-API), REQ-021 (Erfahrungsstufen), REQ-009 (Dashboard-Widgets), REQ-027 (Light-Modus), REQ-024 (Abgrenzung RBAC), REQ-030 (Benachrichtigungen, optional), REQ-050 (Tagebuch-Übersicht — Modul `diary`), REQ-053 (Garten-/Beetplanung — Modul `garden_planner`), UI-NFR-001 (Mobile-First)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.7 | 2026-12-31 | **Widgets einer Dashboard-Vorlage (F-53, #3141, Betreiberentscheidung 2026-12-26):** Sie erscheinen unabhängig von der Erfahrungsstufe; nur ein ausdrücklich ausgeblendetes Modul blendet sie aus (§ 1.1, § 4.3). Für alles andere bleibt die Stufe wirksam. |
| 1.6 | 2026-12-23 | Katalog § 1.3 vollständig an `src/frontend/src/config/moduleCatalog.ts` angeglichen (#3318, Betreiberentscheidungen D1–D6 vom 2026-12-15). **Entfernt:** `care` (kein Modul im Code; `/pflege` ist eine Weiterleitung, #3315 E1), `sensors` und `smart_home` (kein Modul im Code; der Smart-Home-Schalter ist eine eigene Sperre, siehe § 1.3 „Smart-Home-Schalter“). **Geändert:** `automation` hat das Default-Level `beginner` und hängt am Smart-Home-Schalter (`beginner¹`); `ai` heißt „KI-Erkennung“ (der Assistent ist ein eigenes Modul). **Ergänzt:** `aquaponics` (expert), `overwintering` (intermediate), `phases` (expert), `inventory` (expert), `ai_assistant` (beginner; `/ki-assistent`, `/diagnose`), `glossary` (beginner). **`social`** bleibt, markiert als „geplant (REQ-055), noch nicht im Code“. Die Spalte „Beispiel-Navigationspfade“ heißt jetzt **„Navigationspfade“** und führt genau die `navPaths` des Codes; Erläuterungen stehen unter der Tabelle. § 1.1 (Formel), § 4.1 (Typ, Beispiel), § 4.2, § 4.3 (längstes Präfix statt erstem Treffer, Reihenfolge der Sidebar-Prüfung, Smart-Home-Hinweis des `ModuleGuard`), § 4.4, § 5 (Smart-Home ist kein Modul-Chip) und § 6 (Akzeptanzkriterium zur Smart-Home-Sperre) folgen dem Code. Neuer Guard `src/frontend/src/test/guards/moduleCatalogMatchesReq042.test.ts` vergleicht Key, Default-Level, Core-Status, Navigationspfade und Smart-Home-Sperre in beide Richtungen. Keine Verhaltensänderung im Code. |
| 1.5 | 2026-12-15 | Modul `inventory` (InvenTree-Anbindung, `/inventree`, REQ-016) hat das Default-Level **Experte** statt Einsteiger (#3315, Betreiberentscheidung E3 vom 2026-12-15; REQ-021 v1.6). Ein Einsteiger betreibt keine externe InvenTree-Instanz; der Menüpunkt erscheint deshalb erst ab Experte, ein Direktaufruf zeigt den Hinweis „Modul ausgeblendet", und die persönliche Übersteuerung (`enabled`) blendet ihn auf jeder Stufe ein. Der Katalog § 1.3 führt für `inventory` weiterhin keine eigene Zeile; der vollständige Abgleich des Katalogs mit `moduleCatalog.ts` folgt separat (#3318). |
| 1.4 | 2026-12-15 | Katalog § 1.3 für die Module der Sektion Standorte und für `runs` an `moduleCatalog.ts` angeglichen (#3276): `locations` besitzt nur `/standorte/sites`, `/standorte/locations`, `/standorte/slots` und `/standorte/historie` statt des ganzen Präfixes `/standorte`; `tanks` → `/standorte/tanks`, `substrates` → `/standorte/substrates`; `watering` besitzt zusätzlich die Legacy-Liste `/standorte/watering-events` (Menüpunkt „Tank-Gießvorgänge“); `runs` nennt Staffelanbau `/durchlaeufe/succession-plans` unter seinem Präfix. Default-Level und Core-Status unverändert. Die Sektion Standorte ist jetzt für Einsteiger sichtbar (REQ-021 v1.5); Substrate, Tanks und Tank-Gießvorgänge bleiben über ihre Module Experte. Weitere Abweichungen des Katalogs zum Code (u. a. `care`, `sensors`, `smart_home`, `social` ohne Code-Eintrag; `aquaponics`, `overwintering`, `phases`, `inventory`, `ai_assistant`, `glossary` ohne Spec-Zeile) sind nicht Teil dieser Änderung. |
| 1.3 | 2026-10-15 | Modul `garden_planner` („Gartenplan") im Katalog § 1.3 registriert — Kategorie „Pflege & Planung", Default-Level `beginner`, `core: false`, Route `/standorte/sites/:key/plan`. Quelle: REQ-053 v1.4 §21.8 (Betreiberentscheidung O-15), Anhang A Issue 41/67. Der Plan ist **kein eigener Hauptmenüpunkt**, sondern ein Unterpunkt der Site innerhalb des Kern-Moduls `locations` (REQ-021 § 3.3); das Modul steuert den Einstieg („Plan"-Tab/-Schaltfläche an der Site, Feldmodus, Dashboard-Widgets des Plans) und wird an der Site-Detailseite über `isModuleVisible('garden_planner')` geprüft — nicht über das Pfad-Präfix, weil die Route im Pfadraum des Kern-Moduls liegt (§ 4.3). Im Light-Modus (REQ-027) verfügbar. `ModuleKey` um `'garden_planner'` ergänzt. Gemessen (2026-10-15): `moduleCatalog.ts` führt 25 Keys — `social` (v1.2) fehlt dort noch, `aquaponics` ist im Code, aber nicht in § 1.3 registriert (offener Spec-Gap, nicht Teil dieser Änderung). |
| 1.2 | 2026-10-04 | Modul `social` („Pflanzen-Posts: Mastodon & Co.") im Katalog § 1.3 registriert — Kategorie „Pflege & Planung", Default-Level `intermediate`, `core: false`, Navigationspfad `/social`. Quelle: REQ-055 v1.3 PS-UX-001. Das Modul steuert **nur** den Veröffentlichungsteil (Tab „Veröffentlicht", `/social`, Mastodon-Spalte in „Was soll {Name} erzählen?", Verknüpfen); die Tabs „Profil" und „Verlauf" an der Pflanzeninstanz folgen dem Kern-Modul `plants` und sind für alle Erfahrungsstufen sichtbar (Betreiberentscheidung zur Casual-User-Review, REQ-055 §25.2). Ist das Feature instanzweit aus (`SOCIAL_ENABLED=false`), blendet die UI den Eintrag unabhängig von der Präferenz aus. `ModuleKey` um `'diary'` (seit v1.1 fehlend, Spec-Gap) und `'social'` ergänzt. |
| 1.1 | 2026-08-05 | Modul `diary` (Tagebuch) im Katalog § 1.3 registriert — Kategorie „Pflege & Planung", Default-Level `beginner`, `core: false`, Navigationspfad `/tagebuch`. Entscheidung O-07 aus REQ-050 v1.1 § 9; ohne diesen Eintrag wäre die Tagebuch-Übersicht die einzige Seite ohne Sichtbarkeitssteuerung (REQ-050 AK-31). Keine Änderung am Datenmodell, an der API oder an der Tri-State-Logik. |
| 1.0 | 2026-06-20 | Erstversion. Basierend auf Feature-Request [FR-001 Modulare Feature-Sichtbarkeit](../feature-requests/FR-001_Modulare-Feature-Sichtbarkeit.md) / [Issue #243](https://github.com/nolte/kamerplanter/issues/243). |

## 1. Business Case

**User Story (Desinteresse an Modulen):** „Als Zimmerpflanzen-Liebhaber dünge und ernte ich nie — ich möchte Tankmanagement und Erntechargen komplett ausblenden, damit meine Oberfläche aufgeräumt bleibt, auch wenn ich die App ansonsten sicher bedienen kann."

**User Story (Erfahren, aber selektiv):** „Als erfahrener Grower beherrsche ich alle Funktionen, nutze aber nur einen Teil. Die Erfahrungsstufe ‚Experte' zeigt mir alles — ich möchte stattdessen gezielt auswählen, welche Module ich wirklich brauche."

**User Story (Einsteiger mit Spezialinteresse):** „Als Einsteiger interessiere ich mich besonders für Pflanzenschutz, obwohl das normalerweise erst im Experten-Modus erscheint. Ich möchte genau dieses eine Modul zusätzlich einblenden, ohne meine gesamte Oberfläche auf ‚Experte' umzustellen."

**User Story (Wieder einblenden):** „Als Nutzer möchte ich ein ausgeblendetes Modul jederzeit über die Einstellungen wieder aktivieren — ohne dass dabei meine Daten in diesem Modul verloren gegangen sind."

**Beschreibung:**

REQ-021 führt einen dreistufigen UI-Modus ein (Einsteiger / Fortgeschritten / Experte). Diese Abstufung ist **eindimensional**: Sie steuert die Komplexitätstiefe (welche *Felder* und wie viel Detail), bündelt aber ganze Funktionsbereiche starr an eine Stufe. Tankmanagement, Erntechargen, IPM und Kalkulatoren erscheinen z. B. ausschließlich im Experten-Modus — entweder alle oder keiner.

In der Praxis ist das Interesse an Modulen jedoch **orthogonal zur Erfahrung**: Ein botanisch versierter Zierpflanzen-Sammler braucht kein Tankmanagement; ein Balkon-Tomaten-Einsteiger interessiert sich vielleicht gezielt für Pflanzenschutz. Die Erfahrungsstufe allein kann diese persönlichen Präferenzen nicht abbilden.

REQ-042 ergänzt REQ-021 um eine **feingranulare, persönliche Modul-Auswahl**: Der Nutzer kann in den Einstellungen einzelne Funktionsbereiche (Module) gezielt ein- oder ausblenden — unabhängig von, aber aufbauend auf der Erfahrungsstufe. Wie REQ-021 ist auch dies eine **reine Darstellungspräferenz**: Das Backend liefert weiterhin alle Daten, es findet keine Zugriffskontrolle statt, und kein Datensatz wird gelöscht.

### 1.1 Kernkonzepte

**Modul als Funktionsbereich:**
Ein *Modul* ist eine logische Gruppe zusammengehöriger Funktionen, Navigationspunkte, Dashboard-Widgets und Quick-Actions (z. B. „Tankmanagement", „Ernte", „Pflanzenschutz"). Module sind im Frontend deklarativ in einem **Modul-Katalog** definiert (analog zu `fieldConfigs.ts` aus REQ-021).

**Tri-State-Sichtbarkeit (entscheidend):**
Jedes Modul hat aus Nutzersicht drei mögliche Zustände:

| Zustand | Bedeutung |
|---------|-----------|
| `default` | Sichtbarkeit folgt der Erfahrungsstufe (REQ-021) — kein expliziter Eingriff |
| `enabled` | Modul ist **explizit eingeblendet**, auch wenn die Erfahrungsstufe es ausblenden würde |
| `disabled` | Modul ist **explizit ausgeblendet**, auch wenn die Erfahrungsstufe es zeigen würde |

Gespeichert werden **nur die Übersteuerungen** (`enabled` / `disabled`). Module ohne expliziten Eintrag bleiben `default` und folgen automatisch weiter der Erfahrungsstufe. Dadurch wirkt sich ein späterer Stufenwechsel weiterhin auf alle nicht übersteuerten Module aus — die persönliche Auswahl bleibt minimal-invasiv.

**Effektive Sichtbarkeit:**
```
isModuleVisible(modul) =
    if modul.requiresSmartHome
       and not smart_home_enabled:      false       // Smart-Home-Schalter, siehe § 1.3
    elif modul.core:                    true        // Kern-Module nie ausblendbar
    elif override[modul] == 'disabled': false
    elif override[modul] == 'enabled':  true
    else:                               experienceLevelDefault(modul)   // REQ-021
```

**Wirkungsbereich einer Ausblendung:**
Ist ein Modul ausgeblendet, verschwinden konsistent:
- die zugehörigen **Navigationspunkte** in der Seitenleiste (REQ-021 § 3.3),
- die zugehörigen **Dashboard-Widgets** (REQ-009),
- die zugehörigen **Quick-Actions** und Schnellzugriffe.

**Ausnahme für Dashboard-Vorlagen (v1.7, Betreiberentscheidung 2026-12-26):** Wer ein Dashboard aus einer Vorlage anlegt
(REQ-045 §3.11), hat ihre Widgets bewusst gewählt. Für diese Widgets zählt die Erfahrungsstufe nicht: Ausgeblendet werden sie nur,
wenn ihr Modul ausdrücklich `disabled` ist. Das gilt je Widget-Instanz (`shown_at_every_level`), nicht für das Modul:
Navigation, Quick-Actions, andere Widgets und das Standard-Dashboard folgen weiter der Stufe.

Die zugehörigen **Daten bleiben unangetastet**; Wiedereinblenden stellt den vollen Funktionsumfang sofort wieder her.

**Schutz von Kern-Modulen:**
Module mit `core: true` (Dashboard, Meine Pflanzen, Standorte, Einstellungen, Onboarding) sind **nicht** ausblendbar und erscheinen im Einstellungsdialog als fixiert/deaktiviert mit Erklärung.

### 1.2 Abgrenzung

- **Zu REQ-021 (Erfahrungsstufen):** REQ-021 steuert die *Komplexitätstiefe* (Feld-Sichtbarkeit, Detailgrad) entlang einer Stufenachse. REQ-042 steuert die *Auswahl der Funktionsbereiche* (welche Module überhaupt). Beide kombinieren sich: Die Erfahrungsstufe liefert die **Defaults** der Modul-Sichtbarkeit, die persönlichen Toggles **übersteuern** sie punktuell. REQ-042 ersetzt REQ-021 nicht, sondern ergänzt es.
- **Zu REQ-024 (Mandanten/RBAC):** REQ-042 ist **keine** Zugriffskontrolle. Ein ausgeblendetes Modul ist nicht „gesperrt", sondern nur nicht angezeigt. Berechtigungen, Rollen und Tenant-Isolation bleiben unberührt; die Modul-Auswahl ist eine persönliche UI-Präferenz pro Nutzer.
- **Zu REQ-020 (Onboarding):** Der Onboarding-Wizard *darf* eine initiale Modul-Auswahl vorschlagen (siehe § 5), erzeugt aber nur Startwerte. Die laufende Pflege erfolgt in den Einstellungen.
- **Kein Backend-Funktionsverlust:** Alle API-Endpunkte bleiben unverändert verfügbar. Die Filterung ist eine Darstellungsentscheidung des Frontends.

### 1.3 Modul-Katalog (Referenz)

Die folgende Taxonomie leitet sich aus der Navigationsstruktur (REQ-021 § 3.3 `navSectionConfig`/`navItemConfig`) ab. `Default-Level` gibt an, ab welcher Erfahrungsstufe das Modul ohne Übersteuerung sichtbar ist. Kern-Module sind unabhängig vom Level immer sichtbar.

| Modul-Key | Label | Kategorie | Default-Level | Core | Navigationspfade |
|-----------|-------|-----------|---------------|:----:|------------------|
| `dashboard` | Dashboard | Kern | beginner | ✓ | `/dashboard` |
| `plants` | Meine Pflanzen | Kern | beginner | ✓ | `/pflanzen/plant-instances` |
| `locations` | Standorte | Kern | beginner | ✓ | `/standorte/sites`, `/standorte/locations`, `/standorte/slots`, `/standorte/historie` |
| `settings` | Einstellungen | Kern | beginner | ✓ | `/settings` |
| `onboarding` | Onboarding | Kern | beginner | ✓ | `/onboarding` |
| `calendar` | Kalender | Pflege & Planung | beginner | | `/kalender` |
| `watering` | Gießprotokoll | Pflege & Planung | beginner | | `/giessprotokoll`, `/standorte/watering-events` |
| `tasks` | Aufgaben & Workflows | Pflege & Planung | beginner | | `/aufgaben/queue`, `/aufgaben/workflows`, `/aufgaben/tasks` |
| `diary` | Tagebuch | Pflege & Planung | beginner | | `/tagebuch` |
| `garden_planner` | Gartenplan | Pflege & Planung | beginner | | `/standorte/sites/:key/plan` |
| `social` | Pflanzen-Posts (Mastodon & Co.) — geplant (REQ-055), noch nicht im Code | Pflege & Planung | intermediate | | `/social` |
| `nutrition` | Düngung & Nährstoffpläne | Düngung & Wasser | intermediate | | `/duengung/fertilizers`, `/duengung/plans`, `/duengung/feeding-events` |
| `tanks` | **Tankmanagement** | Düngung & Wasser | expert | | `/standorte/tanks` |
| `aquaponics` | Aquaponik | Düngung & Wasser | expert | | `/aquaponik` |
| `substrates` | Substrate | Düngung & Wasser | expert | | `/standorte/substrates` |
| `calculators` | Kalkulatoren (VPD/GDD/EC) | Düngung & Wasser | expert | | `/pflanzen/calculations`, `/duengung/calculations` |
| `ipm` | Pflanzenschutz (IPM) | Pflanzenschutz | expert | | `/pflanzenschutz` |
| `harvest` | **Ernte & Erntechargen** | Ernte | expert | | `/ernte` |
| `post_harvest` | Post-Harvest | Ernte | expert | | `/ernte/nachernte` |
| `runs` | Pflanzdurchläufe | Anbau | expert | | `/durchlaeufe` |
| `propagation` | Vermehrung | Anbau | expert | | `/vermehrung` |
| `overwintering` | Überwinterung | Anbau | intermediate | | `/ueberwinterung` |
| `phases` | Phasen (Definitionen & Abläufe) | Anbau | expert | | `/phasen` |
| `inventory` | Betriebsmittel & Inventar | Inventar & Ausrüstung | expert | | `/inventree` |
| `master_data` | Stammdaten (Arten/Familien/Import) | Stammdaten | intermediate | | `/stammdaten/botanical-families`, `/stammdaten/species`, `/stammdaten/activities`, `/stammdaten/import` |
| `companion` | Mischkultur & Fruchtfolge | Stammdaten | expert | | `/stammdaten/companion-planting`, `/stammdaten/crop-rotation` |
| `automation` | Umgebungssteuerung & Aktorik | Automation | beginner¹ | | `/umgebungssteuerung` |
| `ai` | KI-Erkennung | KI | intermediate | | `/pflanzen/identifikation`, `/pflanzenschutz/erkennung` |
| `ai_assistant` | KI-Assistent | KI | beginner | | `/ki-assistent`, `/diagnose` |
| `glossary` | Glossar | Wissen & Referenz | beginner | | `/glossar` |

¹ Nur mit eingeschaltetem Smart-Home-Schalter sichtbar (siehe „Smart-Home-Schalter“ unten).

**Lesart der Tabelle (verbindlich, per Guard geprüft):** Jede Zeile entspricht genau einem Eintrag in `moduleCatalog.ts` — Modul-Key, Default-Level, Core-Status, Smart-Home-Sperre (`¹`) und die Menge der Navigationspfade stimmen überein, und jeder Eintrag im Code hat eine Zeile. Die Spalte „Navigationspfade“ führt ausschließlich die `navPaths` des Codes, keine Beispiele und keine Erläuterungen. Ausgenommen sind Zeilen, deren Label den Vermerk „geplant (REQ-…), noch nicht im Code“ trägt: Sie beschreiben ein spezifiziertes, noch nicht umgesetztes Modul und dürfen im Code **nicht** vorkommen — sobald das Modul im Code registriert ist, entfällt der Vermerk. Der Guard `src/frontend/src/test/guards/moduleCatalogMatchesReq042.test.ts` schlägt bei jeder Abweichung in einer der beiden Richtungen fehl.

**Navigationspfade sind Präfixe:** Ein Pfad gehört einem Modul, wenn er einem seiner Navigationspfade gleicht oder darunter liegt (`/ernte` besitzt auch `/ernte/batches`, `/durchlaeufe` auch `/durchlaeufe/planting-runs` und den Staffelanbau `/durchlaeufe/succession-plans`, REQ-013). Passen mehrere Präfixe, gewinnt der **längste**: `/ernte/nachernte` gehört `post_harvest` und nicht `harvest`, `/pflanzenschutz/erkennung` gehört `ai` und nicht `ipm`. Daraus folgt:

- `locations` besitzt nicht das ganze Präfix `/standorte`, sondern vier Unterpfade — Substrate (`substrates`), Tanks (`tanks`) und die Legacy-Liste „Tank-Gießvorgänge“ `/standorte/watering-events` (`watering`, Menüpunkt erst ab Experte, REQ-021 § 3.3) gehören anderen Modulen.
- `garden_planner` führt eine parametrisierte Route; sie wird nicht über das Präfix, sondern am Einstiegspunkt gesteuert (Unterpunkt der Site, kein Hauptmenüpunkt, siehe unten und § 4.3).
- Pfade ohne besitzendes Modul (z. B. `/pflege`, eine Weiterleitung in die Aufgaben-Warteschlange, #3315) sind immer sichtbar; ein eigenes Modul `care` gibt es nicht.

**Smart-Home-Schalter (eigene Sperre, kein Modul):** Sensorik und Smart-Home sind **keine** Module des Katalogs — es gibt weder `sensors` noch `smart_home`. Stattdessen trägt ein Modul, das Sensor- oder Aktor-Oberflächen zeigt, im Katalog das Merkmal `requiresSmartHome`; die Tabelle weist diese Module mit `¹` aus. Solange der nutzerbezogene Schalter `smart_home_enabled` (`UserPreference`, REQ-020 v1.6, Default `false`) aus ist, ist ein solches Modul **zwingend ausgeblendet** — unabhängig von der Erfahrungsstufe und auch dann, wenn eine persönliche Übersteuerung `enabled` gesetzt ist. Die Sperre wird vor Core-Status, Übersteuerung und Erfahrungsstufe geprüft (§ 1.1). Ist der Schalter an, gilt die normale Auflösung; das Modul `automation` ist dann ab `beginner` sichtbar, weil die Sektion „Umgebungssteuerung“ in der Navigation kein eigenes Level trägt (REQ-021 § 3.3). Ein Direktaufruf einer so gesperrten Route zeigt den Reaktivierungs-Hinweis mit Verweis auf den Smart-Home-Schalter statt auf die Modul-Einstellungen. Wie die Modul-Sichtbarkeit ist auch diese Sperre eine reine Darstellungsentscheidung; das Backend liefert weiterhin alle Daten.

**Zu `ai` und `ai_assistant`:** `ai` („KI-Erkennung“) umfasst die bildbasierten Funktionen Pflanzenidentifikation und Schädlingserkennung. Der textbasierte KI-Assistent samt Diagnose-Assistent (`/diagnose`, REQ-036) ist das eigene Modul `ai_assistant` mit Default-Level `beginner`. Nur die Menüpunkte von `ai_assistant` folgen zusätzlich dem serverseitigen KI-Feature-Flag (REQ-021 § 3.3); `ai` hängt nicht daran.

**Zu `social` (REQ-055, geplant):** Das Modul steuert nur den Veröffentlichungsteil (Changelog v1.2). Es ist spezifiziert, aber im Code noch nicht registriert; bis dahin gibt es weder Katalogeintrag noch Schalter in den Einstellungen.

> Der Katalog ist erweiterbar. Neue REQs registrieren ihr Modul durch einen Eintrag; das Sichtbarkeitssystem greift automatisch. Die kanonische Quelle der Wahrheit ist `moduleCatalog.ts` (§ 4.1).

**Zu `diary` (REQ-051 §6.2; Modulentscheidung REQ-050 O-07):** Die mandantenweite Tagebuch-Übersicht ist bewusst **kein** Kern-Modul — REQ-050 AK-31 verlangt Abschaltbarkeit, und `core: true` wäre genau der Zustand, in dem ein Nutzer, der kein Tagebuch führt, den Navigationspunkt nicht loswird. Das Default-Level ist `beginner`, weil ein Tagebuch die niedrigschwelligste Funktion des Systems ist (Notiz plus Foto, ohne Fachbegriff); `intermediate` würde sie ausgerechnet vor der Zielgruppe verstecken, für die sie gedacht ist. Die **Erfassung** je Pflanze liegt als Tab an der Pflanzeninstanz-Detailseite (REQ-051 §6.1) und folgt damit dem Kern-Modul `plants`, nicht diesem Eintrag.

**Zu `garden_planner` (REQ-053 §21.8, Betreiberentscheidung O-15):** Der grafische Gartenplan ist ein **Unterpunkt der Site** — erreichbar über die Site-Detailseite (`/standorte/sites/:key/plan`, Feldmodus `?mode=field`) und damit innerhalb des Kern-Moduls `locations`; einen eigenen Hauptmenüpunkt gibt es nicht (REQ-021 § 3.3). Das Modul ist bewusst **kein** Kern-Modul: Wer nur Zimmerpflanzen auf Fensterbänken führt, braucht keinen Grundriss und soll den „Plan"-Einstieg abschalten können. Das Default-Level ist `beginner`, weil der Plan der Einstieg der Outdoor-Zielgruppe ist (REQ-053 §4/§5, Leerzustand GP-UX-010 erklärt den ersten Schritt) und weil das Modul im Light-Modus (REQ-027, anonym, Erfahrungsstufe im localStorage) ohne Übersteuerung sichtbar sein soll — ein höheres Default-Level würde es ausgerechnet vor den Erstnutzern verstecken. Ausgeblendet wird der Einstieg an der Site (Tab/Schaltfläche „Plan", Beet-Sheet im Feldmodus) sowie die plangebundenen Dashboard-Widgets; die Beetverwaltung als Tabelle/Baum (REQ-002) folgt weiter dem Kern-Modul `locations` und bleibt sichtbar. Die Route trägt den `ModuleGuard` (§ 4.3). Die Berechtigungen des Plans (Lesen „Alle Rollen", Ändern „Ab Gärtner", REQ-053 §21.8) sind von dieser Sichtbarkeit unabhängig (§ 1.2).

### 1.4 Light-Modus-Verhalten (REQ-027)

Anonyme Light-Modus-Nutzer besitzen keinen serverseitigen `user_preferences`-Datensatz. Für sie wird `module_visibility` — analog zur Erfahrungsstufe in REQ-021/REQ-027 — im **localStorage** des Browsers gehalten und beim Übergang zu einem registrierten Account in die serverseitige Präferenz migriert.

## 2. Datenmodell

### 2.1 Erweiterung `UserPreference` (REQ-020)

Die bestehende Collection `user_preferences` (1:1 pro User) wird **additiv** um ein Feld erweitert — analoges Vorgehen wie bei `smart_home_enabled` (REQ-020 v1.6):

```python
# domain/models/user_preference.py (Erweiterung)

class ModuleVisibilityState(str, Enum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    # Hinweis: 'default' wird NICHT gespeichert — Abwesenheit eines Keys == default.

class UserPreference(BaseModel):
    # ... bestehende Felder (experience_level, locale, theme, ...) ...

    module_visibility: dict[str, ModuleVisibilityState] = Field(
        default_factory=dict,
        description=(
            "Persönliche Modul-Übersteuerungen. Schlüssel = Modul-Key aus dem "
            "Frontend-Katalog; Wert = explizite Sichtbarkeit. Module ohne Eintrag "
            "folgen der Erfahrungsstufe (REQ-021). Kern-Module werden ignoriert."
        ),
    )
```

### 2.2 Validierungsregeln (Backend)

- **Wert-Enum:** Werte müssen `enabled` oder `disabled` sein (Pydantic-Enum). Andere Werte → HTTP 422.
- **Key-Behandlung:** Modul-Keys werden als **opake Strings** akzeptiert (vorwärtskompatibel — der Katalog ist Frontend-Hoheit). Optional kann eine serverseitige Allowlist (`KNOWN_MODULE_KEYS`) unbekannte Keys mit einer Warnung im Log markieren, lehnt sie aber nicht ab.
- **Kern-Module:** Übersteuerungen für `core: true`-Module werden serverseitig **ignoriert/verworfen** (Defense-in-Depth), die finale Durchsetzung erfolgt im Frontend.
- **Leeres Dict** ist der Normalzustand und bedeutet „alles folgt der Erfahrungsstufe".

## 3. API-Endpunkte

REQ-042 fügt **keine neuen Endpunkte** hinzu, sondern erweitert die bestehenden `UserPreference`-Endpunkte (REQ-020) um das Feld `module_visibility`:

| Methode | Pfad | Beschreibung | Auth |
|---------|------|--------------|------|
| `GET` | `/api/v1/user-preferences` | Liefert nun zusätzlich `module_visibility` | JWT |
| `PATCH` | `/api/v1/user-preferences` | Akzeptiert nun `module_visibility` (vollständig oder partiell) | JWT |

**PATCH-Semantik:** Das übergebene `module_visibility`-Objekt **ersetzt** das gespeicherte vollständig (Set-Semantik), damit das Frontend Übersteuerungen gezielt entfernen kann (Zurücksetzen auf `default` = Key weglassen). Das Frontend sendet stets den vollständigen Übersteuerungs-Satz.

**Optional (Phase 2):** `GET /api/v1/module-catalog` als serverseitige Spiegelung des Katalogs für Nicht-Web-Clients (HA-Integration REQ, MCP-Server REQ-033). In v1 nicht erforderlich.

## 4. Technische Umsetzung (Frontend)

### 4.1 Modul-Katalog `moduleCatalog.ts`

```typescript
// src/config/moduleCatalog.ts
import type { ExperienceLevel } from '../api/types';

export type ModuleKey =
  | 'dashboard' | 'plants' | 'locations' | 'settings' | 'onboarding'
  | 'calendar' | 'watering' | 'tasks' | 'diary' | 'garden_planner'
  | 'nutrition' | 'tanks' | 'aquaponics' | 'substrates' | 'calculators'
  | 'ipm' | 'harvest' | 'post_harvest'
  | 'runs' | 'propagation' | 'overwintering' | 'phases'
  | 'inventory'
  | 'master_data' | 'companion'
  | 'automation' | 'ai' | 'ai_assistant'
  | 'glossary';
// 'social' (REQ-055) ist geplant und noch nicht registriert (§ 1.3).

export interface ModuleDefinition {
  key: ModuleKey;
  /** i18n-Key für das Label, z.B. 'modules.tanks.label' */
  labelKey: string;
  /** i18n-Key für die erklärende Beschreibung im Einstellungsdialog */
  descriptionKey: string;
  /** Gruppierung im Einstellungsdialog, z.B. 'nutrition_water' */
  category: string;
  /** Default-Sichtbarkeit ohne Übersteuerung (folgt REQ-021) */
  defaultLevel: ExperienceLevel;
  /** Kern-Modul: niemals ausblendbar */
  core: boolean;
  /** Navigationspfade (Präfixe), die mit diesem Modul ein-/ausgeblendet werden */
  navPaths: string[];
  /** Smart-Home-Sperre (§ 1.3): ausgeblendet, solange `smart_home_enabled` aus ist */
  requiresSmartHome?: boolean;
}

export const moduleCatalog: Record<ModuleKey, ModuleDefinition> = {
  tanks: {
    key: 'tanks',
    labelKey: 'modules.tanks.label',
    descriptionKey: 'modules.tanks.description',
    category: 'nutrition_water',
    defaultLevel: 'expert',
    core: false,
    navPaths: ['/standorte/tanks'],
  },
  automation: {
    key: 'automation',
    labelKey: 'modules.automation.label',
    descriptionKey: 'modules.automation.description',
    category: 'automation',
    defaultLevel: 'beginner',
    core: false,
    navPaths: ['/umgebungssteuerung'],
    requiresSmartHome: true,
  },
  // ... übrige Module gemäß § 1.3 ...
};
```

### 4.2 Hook `useModuleVisibility`

Kombiniert die Erfahrungsstufe (REQ-021 `useExpertiseLevel`) mit den persönlichen Übersteuerungen aus dem Redux-State. Rückgabewert ist gemäß Hook-Konvention mit `useMemo` stabilisiert.

```typescript
// src/hooks/useModuleVisibility.ts
export function useModuleVisibility() {
  const { isNavVisible } = useExpertiseLevel();           // REQ-021
  const { isSmartHomeEnabled } = useSmartHomeEnabled();   // REQ-020 `smart_home_enabled`
  const overrides = useAppSelector(
    (s) => s.userPreferences.preferences?.module_visibility ?? EMPTY_OVERRIDES,  // stabile Konstante, kein neues Objekt je Aufruf
  );

  return useMemo(() => {
    const isModuleVisible = (key: ModuleKey): boolean => {
      const def = moduleCatalog[key];
      if (def.requiresSmartHome && !isSmartHomeEnabled) return false;  // Smart-Home-Sperre (§ 1.3)
      if (def.core) return true;                           // Kern immer sichtbar
      const override = overrides[key];
      if (override === 'disabled') return false;
      if (override === 'enabled') return true;
      return isNavVisible(def.defaultLevel);               // REQ-021-Default
    };

    const isPathVisible = (path: string): boolean => {
      const owner = findModuleByPath(path);                // längstes passendes Präfix (§ 1.3)
      return owner ? isModuleVisible(owner.key) : true;    // unbekannte Pfade sichtbar
    };

    return { isModuleVisible, isPathVisible, overrides };
  }, [overrides, isNavVisible, isSmartHomeEnabled]);
}
```

### 4.3 Integrationspunkte

- **Sidebar (`Sidebar.tsx`):** Filtert Navigationspunkte zusätzlich zum Erfahrungs-Tiering über `isPathVisible(path)`. Reihenfolge: zuerst die Modul-Prüfung (`isPathVisible` — Smart-Home-Sperre, Übersteuerung, Default-Level des Moduls); ein Menüpunkt, dessen Seite der `ModuleGuard` abweisen würde, wird nie angeboten. Danach gilt das eigene Level des Menüpunkts (REQ-021 § 3.3), außer das besitzende Modul ist per Übersteuerung `enabled` — dann erscheint der Menüpunkt auf jeder Stufe. Das Menüpunkt-Level kann also nur mehr ausblenden als das Modul, nie mehr zeigen. Vor beidem steht für die Menüpunkte von `ai_assistant` das serverseitige KI-Feature-Flag: Meldet der Server die KI-Funktion als abgeschaltet, entfallen sie auch bei einer Übersteuerung `enabled` (§ 1.3).
- **Dashboard (`REQ-009`):** Jedes modulgebundene Widget prüft `isModuleVisible(moduleKey)` vor dem Rendern; ein Widget aus einer Vorlage prüft nur `isModuleDisabled(moduleKey)` (§ 1.1). Ausgeblendete Module erzeugen keine leeren Platzhalter.
- **Quick-Actions / Schnellzugriffe:** Aktionen, die zu einem ausgeblendeten Modul führen, werden entfernt.
- **Deep-Link-Guard (`ModuleGuard`):** Route-Wrapper. Wird eine Route eines ausgeblendeten Moduls direkt per URL aufgerufen, wird die Seite **nicht** mit 404 abgewiesen, sondern zeigt einen Hinweis „Dieses Modul ist ausgeblendet" mit Button „In Einstellungen aktivieren". So gehen geteilte/gespeicherte Links nicht verloren. Ist die Route allein durch den Smart-Home-Schalter gesperrt (§ 1.3), nennt der Hinweis stattdessen den Schalter und führt in dessen Einstellungen.
- **Unterpunkte im Pfadraum eines Kern-Moduls (`garden_planner`, REQ-053):** `isPathVisible` findet den Katalog-Eintrag mit dem **längsten** passenden `navPaths`-Präfix (§ 1.3). Eine konkrete Route wie `/standorte/sites/abc/plan` passt nur auf das Präfix `/standorte/sites` des Kern-Moduls `locations` — das parametrisierte `/standorte/sites/:key/plan` gleicht keinem echten Pfad — und würde dadurch immer als sichtbar gelten. Solche Module werden deshalb **nicht** über das Pfad-Präfix, sondern an ihrem Einstiegspunkt gesteuert: Die Site-Detailseite rendert den „Plan"-Einstieg nur bei `isModuleVisible('garden_planner')`, und die Plan-Route trägt den `ModuleGuard` mit explizitem Modul-Key. Der Katalogeintrag führt die Route trotzdem (Dokumentation, Dashboard-Widgets), parametrisierte Segmente (`:key`) werden beim Präfix-Vergleich nicht ausgewertet.

### 4.4 Einstellungen: Abschnitt „Module & Funktionen"

Abschnitt der Einstellungsgruppe „Anzeige & Verhalten" (`/settings/display#modules`, F-11), neben dem bestehenden `ExperienceLevelSwitcher` aus REQ-021:

- Liste aller nicht-Kern-Module, **gruppiert nach Kategorie** (Akkordeon je Kategorie).
- Pro Modul: `Switch` mit Label, erklärender Beschreibung und einem dezenten Badge, das den aktuellen Effektiv-Zustand zeigt („folgt Erfahrungsstufe: sichtbar/ausgeblendet" vs. „manuell ein/aus").
- **Tri-State-Bedienung:** Ein Switch hat zwei sichtbare Stellungen (ein/aus). Ein zusätzlicher „Zurücksetzen"-Aktionslink pro Modul (oder pro Kategorie) entfernt die Übersteuerung und kehrt zu `default` zurück. Alternativ Drei-Wege-Auswahl (Auto / An / Aus) — Designentscheidung im UI-Refinement.
- **Module mit Smart-Home-Sperre** (§ 1.3) sind bei ausgeschaltetem Smart-Home-Schalter gesperrt dargestellt (Switch deaktiviert, Zustandstext verweist auf den Schalter) und lassen sich hier nicht übersteuern.
- **Kern-Module** werden als deaktivierte, fixierte Einträge mit Tooltip „Grundfunktion, immer sichtbar" dargestellt.
- **Suchfeld** zum schnellen Finden eines Moduls.
- **Empfehlungs-Hinweis:** Optionaler Banner „Basierend auf deiner Erfahrungsstufe empfehlen wir …" (nutzt REQ-021-Level / REQ-020-Onboarding-Antworten).
- Änderungen werden sofort via `PATCH /api/v1/user-preferences` persistiert (optimistic update im Redux-State).
- Mobile-First (UI-NFR-001): vollflächige Akkordeon-Liste, große Touch-Ziele.

## 5. Onboarding-Integration (REQ-020, optional in v1)

Im Onboarding-Wizard (REQ-020) kann ein optionaler Schritt „Was möchtest du nutzen?" eine **initiale Modul-Auswahl** als Chips/Checkboxen anbieten (z. B. „Düngung", „Pflanzenschutz", „Ernte"). Die Auswahl erzeugt initiale `enabled`-/`disabled`-Übersteuerungen. Smart-Home ist kein Modul und damit kein solcher Chip: Der Wizard setzt dafür den eigenen Schalter `smart_home_enabled` (REQ-020, § 1.3). Starter-Kits (REQ-020) können sinnvolle Modul-Sets vorschlagen (z. B. Kit „Zimmerpflanzen" ohne Tankmanagement/Ernte). Dieser Schritt ist überspringbar; ohne Eingabe bleibt alles `default`.

## 6. Akzeptanzkriterien

**Funktional:**
- [ ] In den Einstellungen existiert in der Gruppe „Anzeige & Verhalten" der Abschnitt „Module & Funktionen" (`/settings/display#modules`, F-11) mit nach Kategorie gruppierten Modul-Schaltern.
- [ ] Ein als `disabled` markiertes Modul (z. B. Tankmanagement) verschwindet aus Seitenleiste, Dashboard-Widgets und Quick-Actions.
- [ ] Ein als `enabled` markiertes Modul erscheint auch dann, wenn die aktuelle Erfahrungsstufe es per Default ausblenden würde — ausgenommen ein Modul mit Smart-Home-Sperre bei ausgeschaltetem Schalter.
- [ ] Ein Modul mit Smart-Home-Sperre (`requiresSmartHome`, § 1.3) ist bei `smart_home_enabled == false` auf jeder Erfahrungsstufe und trotz Übersteuerung `enabled` ausgeblendet; mit eingeschaltetem Schalter folgt es der normalen Auflösung.
- [ ] Module ohne Übersteuerung folgen weiterhin automatisch der Erfahrungsstufe; ein Stufenwechsel verändert ihre Sichtbarkeit.
- [ ] Widgets aus einer Dashboard-Vorlage erscheinen auf jeder Erfahrungsstufe; ein als `disabled` markiertes Modul blendet auch sie aus.
- [ ] Kern-Module (Dashboard, Meine Pflanzen, Standorte, Einstellungen, Onboarding) lassen sich nicht ausblenden und werden im Dialog als fixiert dargestellt.
- [ ] Das Ausblenden eines Moduls löscht keine Daten; Wiedereinblenden stellt den vollen Funktionsumfang wieder her.
- [ ] Der direkte URL-Aufruf einer Route eines ausgeblendeten Moduls zeigt einen Reaktivierungs-Hinweis statt eines 404.
- [ ] Eine Übersteuerung kann auf `default` zurückgesetzt werden (Modul folgt wieder der Erfahrungsstufe).

**Technisch:**
- [ ] `module_visibility` wird serverseitig in `user_preferences` persistiert und ist geräte-/sitzungsübergreifend verfügbar.
- [ ] `GET`/`PATCH /api/v1/user-preferences` lesen/schreiben `module_visibility`; ungültige Enum-Werte ergeben HTTP 422.
- [ ] Übersteuerungen für Kern-Module werden serverseitig verworfen.
- [ ] Light-Modus-Nutzer (REQ-027) halten `module_visibility` im localStorage; beim Registrieren erfolgt Migration.
- [ ] `useModuleVisibility` gibt ein `useMemo`-stabilisiertes Objekt zurück (Hook-Konvention).
- [ ] Der Modul-Katalog ist in `moduleCatalog.ts` deklarativ gepflegt; neue Module werden durch einen Katalog-Eintrag integriert.

**Qualität / Konsistenz:**
- [ ] Keine Vermischung mit Rechte-/Rollenkonzept (REQ-024) — rein UI-seitige Präferenz, Backend liefert weiter alle Daten.
- [ ] i18n: Alle Modul-Labels und -Beschreibungen liegen unter `modules.<key>.label` / `modules.<key>.description` (DE/EN).
- [ ] Mobile-First (UI-NFR-001): Der Einstellungs-Tab ist vollständig touch-bedienbar.

## 7. Abhängigkeiten

| REQ/NFR | Beziehung | Impact |
|---------|-----------|--------|
| REQ-020 | Erweitert `UserPreference`/`user_preferences` um `module_visibility`; optionaler Onboarding-Schritt | Mittel (additives Feld) |
| REQ-021 | Liefert die Default-Sichtbarkeit pro Modul; REQ-042 übersteuert punktuell | Hoch (Basismechanik) |
| REQ-009 | Dashboard-Widgets respektieren Modul-Sichtbarkeit | Mittel |
| REQ-027 | Light-Modus: localStorage-Fallback + Migration | Niedrig |
| REQ-024 | Abgrenzung: keine RBAC/Zugriffskontrolle | Niedrig (klärend) |
| REQ-030 | Benachrichtigungen ausgeblendeter Module bleiben unangetastet (kein Stummschalten via Sichtbarkeit) | Niedrig |
| REQ-033 / HA-Integration | Optionaler `module-catalog`-Endpunkt für Nicht-Web-Clients (Phase 2) | Niedrig |
| REQ-053 | Registriert das Modul `garden_planner` (§ 1.3); Einstieg an der Site statt Pfad-Präfix (§ 4.3) | Niedrig (Katalogeintrag) |
| UI-NFR-001 | Mobile-First-Bedienung des Einstellungs-Tabs | Mittel |
