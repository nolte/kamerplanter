# Spezifikation: REQ-032 - Druckansichten & Export

```yaml
ID: REQ-032
Titel: Druckansichten & Export
Kategorie: Ausgabe & Dokumentation
Fokus: Beides
Technologie: Python, FastAPI, React, TypeScript, MUI, WeasyPrint/ReportLab
Status: Entwurf
Version: 1.3 (§2.7.1 Adresse des Etiketts in der Oberfläche)
```

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.3 | 2027-01-02 | **#3518:** Die gedruckte Adresse `/t/{slug}/plants/{key}` hatte keine Route in der Oberfläche, jeder QR-Code endete auf „Seite nicht gefunden“. Neu §2.7.1: Die Oberfläche nimmt Adressen unter `/t/{slug}/` an, wählt den Garten und öffnet die Seite. Die gedruckte Adresse bleibt unverändert, damit alte und neue Etiketten gleich funktionieren. |
| 1.2 (Nachtrag #2542) | 2026-10-30 | **SVG-Download-CSP verschärft (REQ-053 GP-NFR-052 (e), #2542):** `Content-Security-Policy: default-src 'none'` statt `default-src 'none'; style-src 'unsafe-inline'` — das serverseitige SVG trägt weder `style`-Element noch `style`-Attribut. |
| 1.2 | 2026-10-15 | **REQ-053 v1.4 (Anhang A Issue 41/67):** §2.5 „visueller Grundriss" verweist auf die serverseitige Plan-Darstellung aus REQ-053 — `GET /sites/{key}/plan/render.svg` (GP-API-006) und `GET /print/garden-plan/{site_key}` (GP-API-007, REQ-032-Muster, `paper=a4\|a3`, `scale`, `layers`, `locale`). Neuer `PrintTemplateType.GARDEN_PLAN` (§4.1) und API-Zeile (§5). §8: SVG/PDF-Härtung nach REQ-053 GP-NFR-052 — restriktiver WeasyPrint-`url_fetcher` (nur `data:` und Template-Pfade), Jinja-Autoescape, SVG-Allowlist — gilt für **alle** `/print/*`-Endpunkte; der heutige `PrintEngine` ruft `HTML()` ohne `url_fetcher` auf (SSRF/Local-File-Read, eigenes Issue 6d). |
| 1.1 | — | Pflanzen-Infokarten mit QR-Code (§2.7, `/print/plant-labels`, `PlantLabelDialog`). |
| 1.0 | — | Erstversion. |

## 1. Business Case

**User Story (Nährstoffplan drucken):** "Als Grower möchte ich meinen aktuellen Nährstoffplan als übersichtliches PDF ausdrucken und im Growraum aufhängen können — damit ich beim Anmischen nicht ständig aufs Handy schauen muss."

**User Story (Pflegeablauf drucken):** "Als Gärtnerin mit 30 Zimmerpflanzen möchte ich eine Pflege-Checkliste für die aktuelle Woche ausdrucken können — damit ich sie abhaken kann, während ich durch die Wohnung gehe."

**User Story (Ernteprotokoll):** "Als Anbauer möchte ich ein Ernteprotokoll mit Qualitätsbewertungen als PDF exportieren können — zur Dokumentation und für behördliche Nachweise."

**User Story (Standort-Übersicht):** "Als Betreiber eines Gemeinschaftsgartens möchte ich eine druckbare Übersicht aller Beete mit aktueller Belegung erstellen können — zum Aushang am schwarzen Brett."

**User Story (Gießplan drucken):** "Als Urlaubsvertretung möchte ich einen ausgedruckten Gießplan mit Pflanzennamen, Fotos und Mengenangaben bekommen — damit ich die Pflanzen auch ohne App-Zugang pflegen kann."

**Beschreibung:**
In vielen Praxissituationen — Growraum, Gewächshaus, Garten, Gemeinschaftsflächen — ist ein physischer Ausdruck unverzichtbar. Nutzer brauchen druckoptimierte Darstellungen wichtiger Daten, die als PDF exportiert oder direkt über den Browser gedruckt werden können.

REQ-032 definiert ein **generisches Druckansichten-System** mit vordefinierten Templates für die häufigsten Anwendungsfälle. Die Ausgabe erfolgt entweder als browser-optimierte Druckansicht (CSS `@media print`) oder als serverseitig generiertes PDF.

## 2. Druckbare Inhalte

### 2.1 Nährstoffplan (REQ-004)

| Feld | Beschreibung |
|------|-------------|
| Plan-Name | Name des NutrientPlan |
| Phasen-Tabelle | Phase → EC-Ziel, NPK-Verhältnis, Zusätze |
| Mischanleitungen | Pro Phase: Produkt, Menge pro Liter, Mischreihenfolge |
| Wasser-Konfiguration | Basis-EC, pH-Ziel, RO-Anteil |
| Hinweise | CalMag-Korrektur, Flushing-Protokoll |

**Format:** Tabelle mit klarer Phasentrennung, optimiert für A4 Hochformat.

### 2.2 Pflege-Checkliste (REQ-022)

| Feld | Beschreibung |
|------|-------------|
| Zeitraum | Ausgewählter Tag / Woche |
| Pflanzen-Liste | Name, Standort, fällige Aktionen |
| Checkboxen | Zum Abhaken (☐ Gießen, ☐ Düngen, ☐ Schädlingskontrolle) |
| Hinweise | Pflanzspezifische Anmerkungen (z.B. "Tauchbad", "Regenwasser") |

**Format:** Kompakte Liste mit Checkboxen, optimiert für A4 Hochformat.

### 2.3 Gießplan / Urlaubsvertretung (REQ-004 + REQ-022)

| Feld | Beschreibung |
|------|-------------|
| Pflanzen-Karten | Foto, Name, Standort |
| Gießintervall | Wochentage oder Intervall |
| Wassermenge | ml/L pro Pflanze |
| Besonderheiten | "Von unten gießen", "Nebeln", "Kein Kalk" |
| Dünger | Ob ja/nein, welcher, wie viel |

**Format:** Karten-Layout mit optionalem Foto, optimiert für visuell einfache Orientierung.

### 2.4 Ernteprotokoll (REQ-007)

| Feld | Beschreibung |
|------|-------------|
| Charge | HarvestBatch-ID, Datum, Sorte |
| Menge | Frisch-/Trockengewicht |
| Qualitätsbewertung | Score, visuelle/olfaktorische Bewertung |
| Trichom-Stadium | Falls erfasst |
| Behandlungen | Letzte IPM-Anwendungen + Karenz-Status |
| Notizen | Freitext |

**Format:** Formular-Layout, behördentauglich, A4 Hochformat.

### 2.5 Standort-Übersicht / Beetplan (REQ-002)

| Feld | Beschreibung |
|------|-------------|
| Standort-Hierarchie | Zone → Bereich → Beet/Slot |
| Belegung | Aktuelle Pflanzen pro Slot |
| Phasen-Status | Aktuelle Wachstumsphase |
| Fruchtfolge-Info | Vorkultur, Familiengruppe |

**Format:** Tabellarisch oder visueller Grundriss, A4 Querformat.

**Visueller Grundriss (REQ-053):** Die tabellarische Variante bleibt das Template `LOCATION_OVERVIEW` (`/print/location-overview/{location_id}`). Der **maßstäbliche Grundriss** einer Site kommt aus der grafischen Garten-/Beetplanung und wird nicht in diesem Dokument modelliert:

| Endpunkt | Quelle | Inhalt |
|----------|--------|--------|
| `GET /api/v1/t/{slug}/sites/{key}/plan/render.svg` | REQ-053 GP-API-006 | Serverseitiges SVG des Plans (Einheit mm, `viewBox` 1 m = 1 000 Einheiten, Layer als `<g id="layer-…">`, Objekt-IDs als `data-key`; GP-FR-143). Query `scale`, `paper`, `orientation`, `layers`, `locale`, `color` (dieselben Optionen wie das PDF, ohne `bed_list` und `underlay`). Grundlage für PDF und Download. |
| `GET /api/v1/t/{slug}/print/garden-plan/{site_key}` | REQ-053 GP-API-007 | PDF nach dem Muster dieses Dokuments (§3.2). Query `paper=a4\|a3`, `orientation`, `scale=auto\|1:20\|1:25\|1:50\|1:75\|1:100\|1:125\|1:150\|1:200\|1:250\|1:300\|1:400\|1:500` (12 Stufen, REQ-053 GP-FR-142), `layers`, `locale`, `color` (Akzentfarbe der Grenze), `bed_list` (zweite Seite mit der Beetliste), `underlay` (Hintergrundbild unterlegen, Vorgabe aus). Ohne personenbezogene Daten als Vorgabe; A3-Vorschlag bei großen Sites (REQ-053 Anhang A Issue 37). |

Beide Endpunkte sind „Alle Rollen" (REQ-053 §21.8) und unterliegen der SVG/PDF-Härtung aus REQ-053 **GP-NFR-052** (siehe §8): restriktiver WeasyPrint-`url_fetcher`, Jinja-Autoescape, SVG-Element-Allowlist, `Content-Disposition: attachment` + `nosniff` + CSP beim SVG-Download. Die Härtung ist **keine** Besonderheit des Gartenplans — sie gilt für den gemeinsamen `PrintEngine` und damit für alle Templates in §4.1.

Dokumentation: Bedienung in `docs/de/user-guide/garden-plan.md` (Abschnitt „Plan exportieren und Sicherung einspielen"), Technik in `docs/de/architecture/garden-plan.md`.

### 2.6 Pflanzen-Steckbrief (REQ-001)

| Feld | Beschreibung |
|------|-------------|
| Stammdaten | Art, Sorte, Familie |
| Foto | Falls vorhanden |
| Pflegeanforderungen | Licht, Temperatur, Luftfeuchtigkeit |
| Phasen-Zeitplan | Aussaat → Ernte mit Monatsangaben |
| NPK-Bedarf | Pro Phase |
| Mischkultur | Gute/schlechte Nachbarn |

**Format:** Einzelseite pro Pflanze, A4 Hochformat.

### 2.7 Pflanzen-Infokarte / Pflanzenetikett (REQ-001 + REQ-013)

**User Story (Topf-Etikett):** "Als Zimmerpflanzen-Besitzerin möchte ich kleine Karten ausdrucken, die ich in den Topf stecken kann — mit Name, Art und einem QR-Code, der direkt zur Pflanze in der App führt."

**User Story (Growraum-Beschriftung):** "Als Grower möchte ich für jeden Slot im Zelt eine Infokarte drucken mit Sortenname, Pflanzdatum und QR-Code — damit ich beim Rundgang sofort weiß, was wo steht und schnell zur Pflanze in der App springen kann."

**User Story (Gemeinschaftsgarten):** "Als Betreiber eines Gemeinschaftsgartens möchte ich wetterfeste Beetstecker drucken mit Pflanzenname, Gattung und Pflanz-Datum — und einem QR-Code, über den Mitglieder die Pflegehinweise aufrufen können."

**User Story (Sammelausdruck):** "Als Gärtnerin mit 40 Pflanzen möchte ich mehrere Infokarten auf einmal drucken — z.B. alle Pflanzen eines Standorts auf einem A4-Blatt zum Ausschneiden."

| Feld | Sichtbarkeit | Beschreibung |
|------|-------------|-------------|
| QR-Code | Immer | Deep-Link zur PlantInstance oder Species in der App (`/t/{slug}/plants/{key}`) |
| Pflanzenname | Konfigurierbar | Anzeigename / Sortename |
| Wissenschaftlicher Name | Konfigurierbar | Botanischer Name (kursiv) |
| Gattung / Familie | Konfigurierbar | Taxonomische Einordnung |
| Pflanzdatum | Konfigurierbar | Datum der Pflanzung / des Starts |
| Aktuelle Phase | Konfigurierbar | Vegetativ, Blüte, etc. |
| Standort | Konfigurierbar | Raum / Zone / Slot |
| Sorte (Cultivar) | Konfigurierbar | Sortenname falls vorhanden |
| Kurzhinweis | Konfigurierbar | Freitext (z.B. "Nicht direkte Sonne", "Kalkfrei gießen") |

**Konfigurierbar** bedeutet: Der Nutzer kann vor dem Druck wählen, welche Felder auf der Karte erscheinen sollen (Checkbox-Dialog oder Preset).

**Format-Optionen:**
- **Einzelkarte:** Eine Karte pro Seite (A6 oder A7, konfigurierbar)
- **Sammelausdruck:** Mehrere Karten pro A4-Blatt (Raster-Layout, z.B. 2×4 oder 3×3), optimiert zum Ausschneiden mit Schnittmarken
- **QR-Code-Größe:** Min. 20×20mm für zuverlässiges Scannen, auch auf kleineren Karten

**QR-Code-Inhalt:**
- URL zur PlantInstance: `{app_base_url}/t/{tenant_slug}/plants/{plant_key}`
- Alternativ zur Species (bei Steckbrief ohne konkrete Pflanze): `{app_base_url}/species/{species_key}`
- Die `app_base_url` wird aus der Backend-Konfiguration gelesen (Umgebungsvariable `APP_BASE_URL`)
- Die Adresse der PlantInstance ändert sich nicht mehr: Gedruckte Etiketten lassen sich nicht nachziehen. Ein Test vergleicht sie mit den Routen der Oberfläche.

#### 2.7.1 Adressen mit Garten in der Oberfläche (#3518)

Die Seiten der Oberfläche nennen den Garten nicht in der Adresse, er wird in der Gartenauswahl gewählt. Für Links von außen (Etiketten, Werkzeuge des MCP-Servers, REQ-033 §2.6) gibt es die Route `/t/{slug}/{pfad}`:

- `/t/{slug}/plants/{key}` öffnet die Detailseite der Pflanze. Jeder andere Pfad führt auf denselben Pfad ohne `/t/{slug}`. Query und Fragment bleiben erhalten.
- Gefolgt wird nur Pfaden der App. Ein anderer Host, ein Backslash oder ein zweiter Garten in der Adresse (`/t/a/t/b`) ergibt „Seite nicht gefunden“.

| Lage | Verhalten |
|------|-----------|
| Garten ist gewählt | Weiterleitung ohne Rückfrage und ohne eigenen Eintrag im Browser-Verlauf |
| Anderer Garten der Person | Ein Dialog nennt den Garten und fragt. Nach der Bestätigung läuft derselbe Wechsel wie in der Gartenauswahl. Danach lädt die Adresse neu und wird noch einmal geprüft; erst wenn der Garten wirklich gewählt ist, öffnet sich das Ziel. Behält der Browser die Wahl nicht (gesperrter Speicher), erscheint eine Meldung statt einer neuen Frage. Abbrechen behält den Garten und führt zum Dashboard. |
| Kein Mitglied, oder Garten unbekannt | In beiden Fällen dieselbe Meldung. Die Oberfläche kennt nur die eigenen Gärten der Person und fragt den Server nicht nach anderen. |
| Nicht angemeldet | Anmeldung, danach zurück zur Adresse (UI-NFR-014 R-009/R-010) |
| Light-Modus (REQ-027) | Öffnet direkt, gleich welchen Garten die Adresse nennt |
| Kiosk-Modus (UI-NFR-019), anderer Garten | Kein Wechsel, sondern ein Hinweis: Die Kiosk-Oberfläche hat keine Gartenauswahl für den Rückweg. |

- **Ungespeicherte Eingaben:** Führt der Link aus der App heraus von einem Formular weg, fragt zuerst der Schutz vor ungespeicherten Änderungen.
- **Umbenannter Garten:** Der Slug folgt dem Namen (REQ-024). Ältere Etiketten nennen den alten Slug und ergeben die Meldung für einen unbekannten Garten. Sie bietet an, den Eintrag im gerade gewählten Garten zu öffnen; so bleibt das Etikett nutzbar. Vergibt später ein anderer Garten der Person denselben Slug, fragt der Dialog nach diesem Garten, und die Pflanze wird dort nicht gefunden.
- **Entfernte oder gelöschte Pflanze:** Eine entfernte Pflanze (`removed_on`) bleibt lesbar. Gibt es die Pflanze in dem Garten nicht (gelöscht oder in einem anderen Garten), zeigt die Detailseite die Meldung, dass sie nicht gefunden wurde.

### 2.8 Kalender-Übersicht (REQ-015)

| Feld | Beschreibung |
|------|-------------|
| Zeitraum | Monat oder Woche |
| Termine | Tasks, Phasenwechsel, Erntezeitpunkte |
| Farbcodierung | Nach Kategorie |

**Format:** Kalender-Raster, A4 Querformat.

## 3. Ausgabeformate

### 3.1 Browser-Druckansicht (Frontend)

- CSS `@media print` Stylesheets für alle druckbaren Seiten
- Navigations-Elemente, Footer, Sidebar werden ausgeblendet
- Seitenumbrüche an logischen Stellen (`page-break-before`, `page-break-inside: avoid`)
- Druckbare Farben (kein dunkler Hintergrund, kontrastreiche Schrift)
- MUI-Komponente `PrintButton` löst `window.print()` aus

### 3.2 PDF-Export (Backend)

- Endpunkt: `GET /api/v1/t/{tenant_slug}/print/{template_type}/{entity_id}`
- Query-Parameter: `format=pdf` (default), `orientation=portrait|landscape`, `locale=de|en`
- Response: `application/pdf` mit `Content-Disposition: attachment`
- Serverseitige Generierung via HTML-Template → PDF-Rendering
- Gleiche Datenquellen wie die entsprechenden Frontend-Ansichten

### 3.3 CSV-Export (optional)

- Tabellarische Daten (Nährstoffpläne, Ernteprotokolle) zusätzlich als CSV
- Endpunkt: gleicher Print-Endpoint mit `format=csv`
- UTF-8 mit BOM für Excel-Kompatibilität

## 4. Datenmodell

Kein eigenes Datenmodell erforderlich — die Druckansichten greifen auf bestehende Daten aus den referenzierten REQs zu. Die Template-Definitionen sind reine Darstellungslogik.

### 4.1 Print-Template-Registry (Backend)

```python
class PrintTemplateType(str, Enum):
    NUTRIENT_PLAN = "nutrient_plan"        # REQ-004
    CARE_CHECKLIST = "care_checklist"       # REQ-022
    WATERING_PLAN = "watering_plan"         # REQ-004 + REQ-022
    HARVEST_REPORT = "harvest_report"       # REQ-007
    LOCATION_OVERVIEW = "location_overview" # REQ-002
    PLANT_FACTSHEET = "plant_factsheet"     # REQ-001
    PLANT_LABEL = "plant_label"             # REQ-001 + REQ-013
    CALENDAR_VIEW = "calendar_view"         # REQ-015
    GARDEN_PLAN = "garden_plan"             # REQ-053 GP-API-007 (maßstäblicher Grundriss, §2.5)
```

## 5. API-Endpunkte

| Methode | Pfad | Beschreibung |
|---------|------|-------------|
| `GET` | `/api/v1/t/{slug}/print/nutrient-plan/{plan_id}` | Nährstoffplan als PDF |
| `GET` | `/api/v1/t/{slug}/print/care-checklist` | Pflege-Checkliste (Query: `date`, `week`) |
| `GET` | `/api/v1/t/{slug}/print/watering-plan` | Gießplan für Urlaubsvertretung |
| `GET` | `/api/v1/t/{slug}/print/harvest-report/{batch_id}` | Ernteprotokoll |
| `GET` | `/api/v1/t/{slug}/print/location-overview/{location_id}` | Standort-/Beetplan (tabellarisch) |
| `GET` | `/api/v1/t/{slug}/print/garden-plan/{site_key}` | Maßstäblicher Gartenplan als PDF (REQ-053 GP-API-007; Query `paper`, `orientation`, `scale`, `layers`); SVG-Quelle: `/sites/{key}/plan/render.svg` (GP-API-006) |
| `GET` | `/api/v1/t/{slug}/print/plant-factsheet/{species_id}` | Pflanzen-Steckbrief |
| `GET` | `/api/v1/t/{slug}/print/plant-labels` | Pflanzen-Infokarten (Query: `plant_keys`, `fields`, `layout`) |
| `GET` | `/api/v1/t/{slug}/print/calendar` | Kalenderansicht (Query: `month`, `week`) |
| `GET` | `/api/v1/print/templates` | Verfügbare Print-Templates auflisten |

**Query-Parameter (alle Endpunkte):**
- `format`: `pdf` (default) | `csv` (nur bei tabellarischen Templates)
- `locale`: `de` (default) | `en`

**Zusätzliche Query-Parameter für `/print/plant-labels`:**
- `plant_keys`: Komma-separierte Liste von PlantInstance-Keys (Pflicht, min. 1)
- `fields`: Komma-separierte Liste der anzuzeigenden Felder (default: `name,scientific_name,planted_date,qr_code`). Mögliche Werte: `name`, `scientific_name`, `family`, `planted_date`, `current_phase`, `location`, `cultivar`, `note`
- `layout`: `single` (eine Karte pro Seite A6) | `grid_2x4` (8 Karten pro A4, default) | `grid_3x3` (9 Karten pro A4)
- `qr_size_mm`: QR-Code-Seitenlänge in mm (default: `25`, min: `20`, max: `60`)
- Der QR-Code ist immer enthalten und kann nicht abgewählt werden

## 6. Frontend-Integration

### 6.1 PrintButton-Komponente

```typescript
interface PrintButtonProps {
  templateType: PrintTemplateType;
  entityId?: string;
  queryParams?: Record<string, string>;
  variant?: "icon" | "button";  // Icon für Toolbars, Button für Aktionsbereiche
}
```

- Platzierung: In der Toolbar / Aktionsleiste der jeweiligen Detail- oder Listenansicht
- Zwei Modi:
  - **Browser-Druck**: Öffnet druckoptimierte Ansicht im gleichen Tab, löst `window.print()` aus
  - **PDF-Download**: Ruft Backend-Endpoint auf, startet Download

### 6.2 PlantLabelDialog — Konfigurationsdialog für Pflanzen-Infokarten

Vor dem Druck von Pflanzen-Infokarten öffnet sich ein Konfigurationsdialog:

```typescript
interface PlantLabelDialogProps {
  open: boolean;
  onClose: () => void;
  plantKeys: string[];          // Vorausgewählte Pflanzen (z.B. aus Listenauswahl)
  defaultFields?: string[];     // Vorauswahl der Felder
}
```

**Dialog-Inhalt:**
1. **Pflanzenauswahl** — Liste der ausgewählten Pflanzen mit Möglichkeit, weitere hinzuzufügen/zu entfernen
2. **Feld-Checkboxen** — Welche Informationen auf der Karte erscheinen sollen:
   - ☑ Pflanzenname (default: an)
   - ☑ Wissenschaftlicher Name (default: an)
   - ☐ Gattung / Familie
   - ☑ Pflanzdatum (default: an)
   - ☐ Aktuelle Phase
   - ☐ Standort
   - ☐ Sorte
   - ☐ Kurzhinweis (Freitext-Eingabe pro Pflanze)
   - ☑ QR-Code (immer an, nicht abwählbar)
3. **Layout-Auswahl** — Radio-Buttons: Einzelkarte (A6) | 8 pro Seite (2×4) | 9 pro Seite (3×3)
4. **Vorschau** — Schematische Vorschau einer einzelnen Karte mit den gewählten Feldern
5. **Aktion** — "PDF herunterladen"-Button

**Aufrufstellen:**
- PlantInstance-Detailseite (Einzelkarte)
- PlantInstance-Listenansicht (Mehrfachauswahl über Checkboxen → "Etiketten drucken"-Button in Toolbar)
- Standort-Detailseite (alle Pflanzen eines Standorts)

### 6.3 Druckvorschau

- Optionale Vorschau-Ansicht vor dem Druck
- Auswahl des Formats (PDF / Browser-Druck)
- Anpassung von Optionen (Zeitraum, Detailgrad, mit/ohne Fotos)

## 7. Berechtigungen

- Druckansichten unterliegen den gleichen Berechtigungen wie die zugrundeliegenden Daten (REQ-024 RBAC)
- `viewer`-Rolle kann alle Templates drucken, die sie auch lesen darf
- PDF-Endpunkte erfordern gültiges JWT-Token

## 8. Nicht-Funktionale Anforderungen

- PDF-Generierung < 5 Sekunden für Einzeldokumente
- CSS-Print-Stylesheets für alle druckbaren Seiten
- A4-Format als Standard (konfigurierbar)
- Barrierefreie PDFs (Tagged PDF, Dokumenttitel, Sprachattribut)
- i18n: Alle Templates in DE und EN verfügbar
- **SVG/PDF-Härtung (REQ-053 GP-NFR-052, SR-015 — gilt für alle `/print/*`-Endpunkte, nicht nur den Gartenplan):**
  - Die PDF-Erzeugung übergibt WeasyPrint einen restriktiven `url_fetcher`, der nur `data:`-URIs und Pfade unterhalb des Template-Verzeichnisses zulässt. Der heutige `PrintEngine` (`print_engine.py`) ruft `HTML()` **ohne** `url_fetcher` auf; der Default lädt `http(s)://` und `file://` — SSRF und Local-File-Read über nutzerkontrollierte Felder (Pflanzenname, Notiz) in jedem bestehenden Template. Behebung als eigenes Issue (REQ-053 Anhang A 6d), nicht erst mit dem Gartenplan.
  - Jinja-Autoescape ist für alle Print-Templates aktiv; nutzerkontrollierter Text wird kontextgerecht escaped (Text **und** Attribut).
  - Bilder (Fotos in Gießplan, Steckbrief, Infokarte) werden ausschließlich als serverseitig eingebettete `data:`-URIs aus NFR-013-Attachments des Mandanten eingebunden, nie per URL aus dem Template.
  - Serverseitig erzeugtes SVG (GP-API-006) emittiert nur eine Element-Allowlist ohne `href`/`xlink:href`/`style url()`/`foreignObject`/`script`/`image`; Download mit `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'` (kein `style-src`: das SVG trägt weder `style`-Element noch `style`-Attribut, REQ-053 #2542).
  - Negativtest (REQ-053 GP-ACC-045): ein Name `"><image href="http://169.254.169.254/"/>` bzw. `file:///etc/passwd` erzeugt weder Abruf noch Element — als Test gegen den gemeinsamen Engine, damit er jedes Template abdeckt.

## 9. Erweiterbarkeit

Das Template-System ist so gestaltet, dass neue druckbare Inhalte mit minimalem Aufwand hinzugefügt werden können:

1. Neuen `PrintTemplateType`-Enum-Wert definieren
2. HTML-Template erstellen
3. Daten-Aggregations-Funktion im zugehörigen Service implementieren
4. Route registrieren

Künftige Template-Kandidaten:
- IPM-Inspektionsprotokoll (REQ-010)
- Substrat-Wartungsplan (REQ-019)
- Vermehrungsprotokoll (REQ-017)
- Einkaufsliste / Materialbedarf
