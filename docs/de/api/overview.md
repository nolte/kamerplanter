# API-Überblick

Die Kamerplanter-API ist eine REST-API, die auf [FastAPI](https://fastapi.tiangolo.com/) basiert. Alle Endpunkte geben JSON zurück und folgen etablierten HTTP-Konventionen. Eine interaktive Dokumentation mit Swagger UI steht unter `/api/v1/docs` bereit.

---

## Basis-URL

```
http://localhost:8000/api/v1
```

In Produktionsumgebungen wird die API über Traefik als Ingress-Controller unter der konfigurierten Domain erreichbar.

## Interaktive Dokumentation

| URL | Inhalt |
|-----|--------|
| `/api/v1/docs` | Swagger UI — alle Endpunkte direkt ausprobieren |
| `/api/v1/redoc` | ReDoc — lesbare Referenzdokumentation |
| `/api/v1/openapi.json` | OpenAPI-Schema (JSON) — für Code-Generierung |

### OpenAPI-Schema beziehen

Das OpenAPI-Dokument lässt sich auf drei Wegen beziehen — welcher passt, hängt davon ab, wer es benötigt und wofür:

| Weg | Adressat | Bezugsort |
|-----|----------|-----------|
| Lokal aus dem Code erzeugen | Entwickler mit lokalem Checkout | `task openapi:export` — schreibt das Dokument reproduzierbar nach `src/backend/openapi.json`, ganz ohne laufende Datenbank oder Backend (gitignored — es ist ein Build-Artefakt und wird nie eingecheckt) |
| Workflow-Artefakt der CI | Personen mit Zugriff auf die GitHub-Actions-Läufe | Bei jeder Backend-Änderung frisch exportiert und mit [Spectral](https://github.com/stoplightio/spectral) gelintet — Artefakt `openapi` im jeweiligen Lauf der `api-docs`-Lane, Abschnitt „Artifacts" |
| Release-Asset | Externe Konsumenten ohne Checkout, etwa für Client-Code-Generierung | `https://github.com/nolte/kamerplanter/releases/latest/download/openapi.json` — der empfohlene Weg |

Jeder veröffentlichte Release hängt das aktuelle OpenAPI-Dokument unter dem stabilen, versionslosen Namen `openapi.json` an. Diese Namensgebung ist bewusst gewählt: Nur so bleibt der Dauerlink `releases/latest/download/openapi.json` funktionsfähig und zeigt immer auf die zuletzt veröffentlichte Version.

Wer sich stattdessen auf eine bestimmte Version festlegen möchte, lädt das Asset von der [Release-Übersicht](https://github.com/nolte/kamerplanter/releases) des gewünschten Tags herunter — Releases, die vor der Einführung dieses Assets veröffentlicht wurden, enthalten es allerdings nicht.

---

## Deployment-Modi

Das Verhalten der API hängt vom konfigurierten Deployment-Modus ab. Den aktuellen Modus liefert der Mode-Endpunkt:

```http
GET /api/v1/mode
```

```json
{
  "mode": "full",
  "features": {
    "auth": true,
    "multi_tenant": true,
    "privacy_consent": true
  }
}
```

### `full` (Standard)

Vollständiger Betrieb mit Authentifizierung, Mandantenverwaltung und DSGVO-Funktionen. Alle Auth-Endpunkte sind aktiv. Jede Anfrage muss authentifiziert sein (außer `health`, `mode` und öffentliche OAuth-Callbacks).

### `light`

Aktiviert durch `KAMERPLANTER_MODE=light`. Kein Login erforderlich — alle Endpunkte sind ohne Authentifizierung zugänglich. Geeignet für lokale Einzelnutzer-Installationen ohne Multi-Tenant-Bedarf. Die Auth-Router (`/auth/...`) sind in diesem Modus deaktiviert.

!!! warning "Light-Modus nicht für produktiven Multi-User-Betrieb"
    Im Light-Modus gibt es keine Zugriffskontrolle. Setzen Sie diesen Modus ausschließlich für isolierte lokale Instanzen ein.

---

## URL-Struktur

Die API unterscheidet zwischen **globalen Ressourcen** und **mandantengebundenen Ressourcen**.

### Globale Ressourcen

Stammdaten wie Pflanzenarten, botanische Familien und IPM-Referenzdaten sind global — sie gehören keinem einzelnen Mandanten.

```
GET  /api/v1/species/
GET  /api/v1/species/{key}
GET  /api/v1/botanical-families/
GET  /api/v1/cultivars/
GET  /api/v1/ipm/pests/
GET  /api/v1/starter-kits/
```

### Mandantengebundene Ressourcen

Alle nutzerspezifischen Daten (Pflanzen, Durchläufe, Sensoren, Tanks usw.) sind einem Mandanten zugeordnet und werden über den Mandanten-Slug in der URL adressiert:

```
/api/v1/t/{tenant_slug}/...
```

Beispiele:

```
GET  /api/v1/t/mein-garten/plant-instances/
POST /api/v1/t/mein-garten/planting-runs/
GET  /api/v1/t/mein-garten/tanks/
GET  /api/v1/t/mein-garten/tasks/
```

Der Tenant-Slug wird bei der Registrierung automatisch aus dem Nutzernamen generiert (persönlicher Mandant). Für Gemeinschaftsgärten kann ein separater Mandant angelegt werden.

### Health-Endpunkte

Die Health-Endpunkte erfordern keine Authentifizierung und sind für Kubernetes-Liveness- und Readiness-Probes vorgesehen:

```
GET /api/v1/health/live    → {"status": "alive"}
GET /api/v1/health/ready   → {"status": "ready", "database": true}
```

---

## Endpunkt-Übersicht

Die folgende Tabelle listet alle verfügbaren Router-Gruppen. Im Full-Modus sind `auth`-, `oidc-providers`- und `platform-admin`-Routen zusätzlich aktiv.

### Globale Endpunkte

| Gruppe | Pfad-Präfix | Beschreibung | REQ |
|--------|------------|--------------|-----|
| Authentifizierung | `/auth` | Login, Registrierung, Token, OAuth (nur full) | REQ-023 |
| Nutzer | `/users` | Eigenes Profil, Passwort ändern, Sessions | REQ-023 |
| Mandanten | `/tenants` | Mandanten-CRUD, Mitgliedschaften, Einladungen | REQ-024 |
| Botanische Familien | `/botanical-families` | Pflanzenfamilien-Stammdaten | REQ-001 |
| Arten | `/species` | Pflanzenarten-Stammdaten | REQ-001 |
| Sorten | `/species/{key}/cultivars` | Kultursorten (unterhalb einer Art) | REQ-001 |
| Lebenszyklen | `/species/{key}/lifecycle` | Lebenszyklus-Konfigurationen pro Art | REQ-003 |
| Wachstumsphasen | `/growth-phases` | Globale Phasendefinitionen | REQ-003 |
| Pflanzenphasen | `/plant-instances/{key}/phases` | Phasenübergänge einer Einzelpflanze | REQ-003 |
| Profile | `/profiles` | Anforderungs- und Nährstoffprofile | REQ-004 |
| Standorttypen | `/location-types` | Standorttyp-Stammdaten | REQ-002 |
| Substrate | `/substrates` | Substrattypen und -chargen | REQ-019 |
| Anreicherung | `/enrichment` | GBIF/Perenual-Datenanreicherung | REQ-011 |
| Familienbeziehungen | `/family-relationships` | Schädlingsrisiken und Kompatibilität pro Pflanzenfamilie | REQ-001 |
| Companion-Planting | `/companion-planting` | Mischkultur-Empfehlungen | REQ-028 |
| Fruchtfolge | `/crop-rotation` | Rotationsvalidierung | REQ-002 |
| IPM (global) | `/ipm` | Schädlinge, Krankheiten, Behandlungen — Stammdaten | REQ-010 |
| Berechnungen | `/calculations` | EC/VPD/Sonnenstands-Berechnungen, Vernalisierung, Slot-Kapazität | REQ-004 |
| Pflegeerinnerungen | `/care-reminders` | Automatische Pflegepläne | REQ-022 |
| Starter-Kits | `/starter-kits` | Vorkonfigurierte Pakete | REQ-020 |
| Import | `/import` | CSV-Import für Stammdaten | REQ-012 |
| Aktivitäten | `/activities` | Aktivitätsdefinitionen (Gießen, Düngen, etc.) | REQ-006 |
| Aktivitätspläne | `/activity-plans` | Anwendung (`/apply`) von Aktivitätsplänen auf Durchläufe und Pflanzen | REQ-006 |
| Wissensdatenbank | `/knowledge` | RAG-basierte Suche und KI-Antworten (optional) | — |
| MCP-Server | `/mcp` | Werkzeug-Schnittstelle für externe LLM-Clients (Service-Account-Auth, opt-in) | REQ-033 |
| Beobachtungen | `/observations` | TimescaleDB-Status | REQ-005 |
| Health | `/health` | Liveness und Readiness | — |
| Modus | `/mode` | Aktueller Deployment-Modus (full/light) | REQ-027 |

### Mandantengebundene Endpunkte (`/t/{slug}/...`)

| Gruppe | Pfad-Präfix | Beschreibung | REQ |
|--------|------------|--------------|-----|
| Standorte | `/sites` | Standort-CRUD, Standorthierarchie, Sensoren | REQ-002 |
| Bereiche | `/locations` | Bereiche und Unter-Standorte | REQ-002 |
| Stellplätze | `/slots` | Slot-Verwaltung innerhalb von Bereichen | REQ-002 |
| Pflanzeninstanzen | `/plant-instances` | Einzelpflanzen-Tracking | REQ-001 |
| Pflanzdurchläufe | `/planting-runs` | Batch-Verwaltung, Phasen, Tagebuch | REQ-013 |
| Tanks | `/tanks` | Tankzustände, Befüllungen, Wartung, Sensoren | REQ-014 |
| Düngemittel | `/fertilizers` | Düngemittel, Bestände, Unverträglichkeiten | REQ-004 |
| Nährstoffpläne | `/nutrient-plans` | EC-basierte Nahrungspläne, Kanäle, Dosierungen | REQ-004 |
| Düngeereignisse | `/feeding-events` | Dokumentation von Düngegaben | REQ-004 |
| Gießereignisse | `/watering-events` | Bewässerungsprotokoll mit Bestätigung | REQ-004 |
| Gießprotokoll | `/watering-logs` | Detailliertes Bewässerungsprotokoll | REQ-004 |
| IPM (Mandant) | `/ipm` | Mandantenspezifische Inspektionen und Behandlungen | REQ-010 |
| Ernte | `/harvest` | Erntedokumentation und Karenz-Gate | REQ-007 |
| Aufgaben | `/tasks` | Aufgabenplanung, Workflows, Queue | REQ-006 |
| Aktivitätspläne (Mandant) | `/activity-plans` | Generierung (`/generate`) sowie Bearbeiten und Löschen einzelner Aufgabenvorlagen (`/templates/{key}`) | REQ-006 |
| Kalender | `/calendar` | iCal-Feeds, Aussaatkalender, Saisonübersicht | REQ-015 |
| Onboarding | `/onboarding` | Einrichtungsassistent | REQ-020 |
| Starter-Kits | `/starter-kits` | Kit-Anwendung für Mandanten | REQ-020 |
| Nutzerpräferenzen | `/user-preferences` | Erfahrungsstufe, Sprache | REQ-021 |
| Favoriten | `/favorites` | Pflanzen-Favoriten und Nährstoffplan-Matching | — |
| Nährstoffberechnungen | `/nutrient-calculations` | Mischprotokoll, Spülung, Runoff, Mischsicherheit, Wassermischung, EC-Budget | REQ-004 |
| Benachrichtigungen | `/notifications` | Benachrichtigungen, Präferenzen, Test-Versand | REQ-022 |
| Beobachtungen | `/observations` | Sensordaten-CRUD (TimescaleDB) | REQ-005 |
| Druckansichten | `/print` | PDF-Export für Nährstoffpläne, Pflegelisten, Pflanzschilder | REQ-032 |

### Admin-Endpunkte

| Gruppe | Pfad-Präfix | Beschreibung | REQ |
|--------|------------|--------------|-----|
| Plattform-Admin | `/admin/platform` | Statistiken, Mandanten-, Nutzerverwaltung | REQ-024 |
| OIDC-Provider | `/admin/oidc-providers` | Föderierte Authentifizierungs-Provider | REQ-023 |
| Einstellungen | `/admin/settings` | Home-Assistant-Konfiguration, Pflanzenerkennung (maskiert) | REQ-018 / REQ-029 |
| Pflanzenerkennung-Einstellungen | `/admin/settings/plant-identification` | Pl@ntNet-API-Key verwalten (setzen, prüfen, entfernen) | REQ-029 |

Die Pflanzenerkennung-Einstellungsendpunkte sind ausschließlich für Nutzer mit der Plattform-Rolle **admin** zugänglich. Der Key erscheint in keiner Response im Klartext.

| Methode | Endpunkt | Beschreibung |
|---------|---------|--------------|
| `GET` | `/admin/settings` | Plattformeinstellungen inkl. `plant_identification` (Key-Quelle + masked flag) |
| `PUT` | `/admin/settings/plant-identification` | Pl@ntNet-API-Key speichern (ersetzt vorhandenen DB-Eintrag) |
| `POST` | `/admin/settings/plant-identification/test` | Key gegen Pl@ntNet prüfen — gibt Gültigkeitsstatus und verbleibende Tageskontingent zurück |
| `DELETE` | `/admin/settings/plant-identification` | Gespeicherten Key aus der Datenbank entfernen |

---

## Anfrage- und Antwortformat

Alle Request-Bodies und Responses verwenden `application/json`. Eine explizite `Content-Type: application/json`-Kopfzeile ist für POST/PUT/PATCH-Anfragen erforderlich.

### Paginierung

Listenendpunkte antworten mit einem JSON-Array und lesen ein begrenztes Fenster über die Query-Parameter `offset` und `limit`:

```http
GET /api/v1/t/mein-garten/plant-instances?offset=0&limit=50
```

| Parameter | Standard | Bereich | Bedeutung |
|---|---|---|---|
| `offset` | `0` | ≥ 0 | Anzahl der Einträge, die übersprungen werden |
| `limit` | `50` | 1–200 | Höchstzahl der Einträge pro Antwort; `limit=201` wird mit `422` abgelehnt |

Die Antwort enthält keine Gesamtzahl. Du liest die nächste Seite, bis eine Seite kürzer als `limit` ist. Einen Parameter wie `include_total` gibt es deshalb nicht: Seit Issue #2131 zählt auch intern keine Liste mehr bei jeder Seite alle Einträge nach — weder die Wachstumslisten eines Gartens (Aufgaben, Tagebuch, Inspektionen, Behandlungen, Ernte, Vermehrung, Durchläufe, Importe) noch die Kataloge und Einstellungslisten (Standorte, Tanks, Dünger, Nährstoffpläne, Folgesaaten, Überwinterung, Bewurzelungsprotokolle, Workflow-Vorlagen, Tätigkeiten, Schädlinge, Krankheiten, Behandlungen, Erntemerkmale, Phasen).

!!! warning "Ohne `limit` erhältst du nur die ersten 50 Einträge"
    Seit Issue #2131 sind auch diese Listen begrenzt, die bisher **jeden** Eintrag lieferten: `GET /admin/platform/tenants`, `GET /admin/platform/users`, `GET /tenants/{slug}/invitations`, `GET /t/{slug}/ai/conversations`, `GET /t/{slug}/tasks/plants/{plant_key}`, `GET /t/{slug}/post-harvest/{key}/observations`, `GET /tenants/{slug}/members`, `GET /tenants/{slug}/assignments`, `GET /admin/platform/tenants/{tenant_key}/members`, `GET /t/{slug}/tasks/workflows/{key}/executions`, `GET /t/{slug}/inventree/references` und `GET /t/{slug}/propagation/stats/by-cultivar`. Ein Client, der dort kein `limit` schickt, bekommt jetzt die ersten 50 Einträge statt aller. Lies mehr Seiten mit `offset`.

**Cursor statt `offset`.** Die Listen `GET /t/{slug}/plant-instances`, `/watering-logs`, `/watering-events` und `/feeding-events` sind nach `key` sortiert und nehmen zusätzlich `after` an: den `key` des letzten Eintrags der vorigen Seite.

```http
GET /api/v1/t/mein-garten/watering-logs?limit=200
GET /api/v1/t/mein-garten/watering-logs?limit=200&after=<key des letzten Eintrags>
```

Eine leere Seite beendet die Liste. Eine Seite mit `after` kostet bei Eintrag 50 000 so viel wie die erste, eine Seite mit `offset=49950` liest dagegen alle Einträge davor. `after` und ein `offset` größer 0 zusammen lehnt die API mit `422` ab, ebenso einen `after`-Wert mit Zeichen, die in einem Schlüssel nicht vorkommen.

### Aktuelle Dosierungen einer Pflanze oder eines Durchlaufs

```http
GET /api/v1/t/mein-garten/plant-instances/{key}/current-dosages
GET /api/v1/t/mein-garten/plant-instances/{key}/active-channels
GET /api/v1/t/mein-garten/planting-runs/{key}/current-dosages
GET /api/v1/t/mein-garten/planting-runs/{key}/active-channels
```

Ohne Parameter leitet der Server die Planwoche aus dem Beginn der aktuellen Phase ab. `current_week` ist optional und meint eine Woche des Nährstoffplans, durchgezählt über alle Phasen: nicht die Woche innerhalb der Phase und nicht die Kalenderwoche. `current-dosages` einer Pflanze nimmt zusätzlich `plan_key` an und wertet dann diesen Plan statt des zugewiesenen aus.

| Feld | Bedeutung |
|---|---|
| `time_base` | Was die Wochen des Eintrags zählen: `from_planting` (seit der Pflanzung) oder `calendar_year` (Kalenderwochen) |
| `plan_week` | Die Planwoche, für die geantwortet wird; bei `calendar_year` die Kalenderwoche des Plans |
| `matched_by` | `phase`: Eintrag der aktuellen Phase; `week`: Eintrag einer anderen Phase, der diese Woche abdeckt |
| `phase_overrun`, `overrun_weeks` | Die Phase dauert länger als geplant; ihr letzter Eintrag gilt weiter |

Phasen-Einträge eines Nährstoffplans nehmen `time_base` beim Anlegen und Ändern an und liefern es zurück. Ohne Angabe gilt `from_planting`.

Gibt es keine Dosierung, antwortet `current-dosages` mit `200` und `{"message": "...", "reason": "no_plan"}` oder `"no_matching_entry"`. Nur diese Antwort enthält `message`. `active-channels` liefert dann eine leere Liste, ebenso für einen Eintrag ohne Kanal; `current-dosages` nennt in diesem Fall trotzdem Phase und Woche.

### Datumsformat

Alle Datums- und Zeitangaben folgen ISO 8601 im UTC-Format:

```
2026-03-17T10:30:00Z
```

---

## Rate Limiting

Zur Missbrauchsvermeidung sind sensible Endpunkte mit Rate Limits versehen:

| Endpunkt-Gruppe | Standard-Limit |
|----------------|---------------|
| Auth-Endpunkte (`/auth/login`, `/auth/register`) | 20 Anfragen/Minute pro IP |
| Allgemeine API-Endpunkte | 100 Anfragen/Minute |

Bei Überschreitung antwortet die API mit HTTP `429 Too Many Requests`.

---

## CORS-Konfiguration

Erlaubte Origins werden über die Umgebungsvariable `CORS_ORIGINS` als kommagetrennte Liste konfiguriert:

```bash
CORS_ORIGINS=https://app.kamerplanter.example.com,https://admin.kamerplanter.example.com
```

Standardmäßig sind `http://localhost:3000` und `http://localhost:5173` (Vite-Dev-Server) erlaubt.

---

## Sicherheits-Header

Jede API-Antwort enthält folgende Sicherheits-Header:

| Header | Wert |
|--------|------|
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` |
| `Strict-Transport-Security` | Immer aktiv (auch mit `DEBUG=true`) |

---

## Siehe auch

- [Authentifizierung](authentication.md) — Token-Workflow und API-Keys
- [Fehlerbehandlung](error-handling.md) — Fehlerstruktur und Fehlercodes
- [Service Accounts](service-accounts.md) — M2M-Zugriff per API-Key, je Garten von der Leitung angelegt
- [MCP-Server](mcp-server.md) — externe LLM-Clients als Kamerplanter-Werkzeug
- [Lokale Entwicklungsumgebung](../development/local-setup.md) — Backend lokal starten
