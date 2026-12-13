---
ID: NFR-015
Titel: OWASP-ZAP-Security-Scanning — Tiefes DAST-Scanning Frontend & Backend
Kategorie: Sicherheit / Qualitätssicherung
Unterkategorie: DAST, Dynamic Application Security Testing, Authenticated Scanning
Fokus: Beides (Zierpflanze & Nutzpflanze)
Technologie: OWASP ZAP, ZAP Action (Baseline / Full / API), AjaxSpider, GitHub Actions, SARIF
Status: Genehmigt
Priorität: Hoch
Version: 1.6
Autor: QA / Security Engineering
Datum: 2026-04-28
Tags: [security, dast, zap, owasp, ajax-spider, active-scan, passive-scan, api-scan, authenticated-scan, sarif, ci-gate]
Abhängigkeiten: [NFR-007, NFR-008, NFR-008a, NFR-009, NFR-014]
Betroffene Module: [src/backend, src/frontend, helm, .github/workflows, tests/security]
---

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.6 | 2026-12-13 | §4.1: Die Vorbedingung für den Einweg-Branch eines Fork-Scans ist genauer gefasst: `gh cache list --ref <ref>` zeigt vor dem Dispatch höchstens Einträge der Push-Läufe mit dem Code von `develop`, nicht „nichts“ — der Lauf von `backend-guards.yml`, den das Anlegen startet, kann einen setup-uv-Eintrag speichern, wenn der von `develop` verdrängt wurde (Nachtrag aus dem Review von #3291, #3273). |
| 1.5 | 2026-12-13 | §4.1: Ein Dispatch-Scan mit Pull-Request-Nummer läuft nicht mehr auf `develop` oder einem Tag: Job-`if:` plus sichtbarer Abbruch, Aufruf mit `--ref <branch>` statt `--ref develop` (Betreiberentscheidung 2026-12-13, #3289). Bis dahin konnte Code aus dem Pull Request über das Cache-Token des Jobs Einträge im Actions-Cache-Scope von `develop` hinterlegen — abgeleitet, nicht gemessen. Veröffentlichung ohne Actions-Cache (NFR-014 §4.1). |
| 1.4 | 2026-12-13 | §4.1: Ein per `workflow_dispatch` mit Pull-Request-Nummer gestarteter Scan meldet sich nicht mehr bei Docker Hub an — der Login-Schritt war mit `github.event.pull_request.head.repo.fork != true` gegated, in diesem Workflow ohne `pull_request`-Trigger immer wahr — und lehnt eine Nummer ab, die nicht nur aus Ziffern besteht (Betreiberentscheidung 2026-12-13, #3282). Festgehalten, dass diese Lane kein SARIF hochlädt und ein Dispatch-Scan kein Issue öffnet; Restpfad über das weiterhin referenzierte `DOCKERHUB_TOKEN` dokumentiert und akzeptiert. |
| 1.3 | 2026-10-12 | §4.2: Rate-Limits im Scan-Stack (#2248). Der Merge-Scan lief gegen den `backend`-Dienst mit den Produktions-Budgets, und ZAP erschöpfte sie: der Wechsel zwischen der Antwort des Handlers und 429 mitten in einer Probe-Serie erzeugte ein falsches „SQL Injection“ (Regel 40018) auf `/privacy/email-change/revert`. `docker-compose.security.override.yml` hebt jetzt die Budgets der Routen an, die der anonyme Scan vor dem Limiter erreicht; die Anwendung und der Chart behalten ihre Werte. Klassifizierung jedes Limits durch `src/backend/tests/unit/guards/test_scan_stack_rate_limits.py`. |
| 1.2 | 2026-09-03 | §4.3/§5.3: Scan-Budget der Nightly korrigiert. Das Beispiel trug `-T 60`, doch `-T` begrenzt in `zap-full-scan.py` nur den ZAP-Start und das Warten auf den Passiv-Scan — Spider und Active Scan liefen unbegrenzt, und 4 von 8 Nächten (2026-08-27 bis 09-02) endeten mit totem Runner statt Report. Jetzt: `-m 15` für beide Spider, `-T 15` für Start und Passiv-Scan-Wartezeit, Active-Scan-Grenze 60 min über `zap_hooks.py` (einziger Ort, an dem sie gesetzt werden kann), Job-Timeout (240 min, nicht 6 h — §5.3 korrigiert) bleibt das Ceiling; der Hook meldet nach den Scans den Active-Scan-Fortschritt, damit ein gekappter Scan nicht wie ein vollständiger aussieht. |
| 1.1 | 2026-04-29 | Spec-Followup nach PR-#115-Review: §3.2 von einem klassischen Authentication-Script auf ein **HttpSender-Script** umgestellt (Bearer-Header für ALLE Folgerequests, JWT-Refresh bei 401). §3.3 um konkretes **Passive-Rule-Script-Skelett** für Cross-Tenant-Detection erweitert (extrahiert Tenant aus URL und JWT-Payload, raised High-Alert bei Mismatch). §5.1 Severity-Mapping auf striktes 1:1-Mapping ZAP→NFR-Modell mit expliziter Critical-Eskalations-Regel für Cross-Tenant. §4.1 Beschreibung: Baseline-Profil aktiviert AjaxSpider explizit auch passive (nicht erst im Full). §4.3 Replacer-Konfig in `zap-context.xml` zentralisiert statt CLI-Override. Drei Test-Identitäten als Pflicht-Pre-Deploy-Check ergänzt (dürfen nicht in Prod-DB-Snapshots auftauchen). §3.1 Domain-Korrektur: `@kamerplanter.test` (von Pydantic abgelehnt) → `@zap.kamerplanter.example`; Setup-Tooling unter `tests/security/zap-setup/` statt im Backend-Code; Pre-Deploy-Check als AQL-Daten-Prüfung formuliert. PR-#117-Review-Followup: §4.2 um zwei Pässe (auth + anonym) für Auth-Bypass-Detection erweitert (Findings-Logik-Tabelle, Out-of-Scope-Routen referenziert §3.4). §3.2 dokumentiert die Limitation, dass ZAP einen 401-Request nicht automatisch nach `refreshToken()` replay-t — Mitigation über erhöhte Test-Token-Lifetime und Pre-Auth via Setup-Skript. |
| 1.0 | 2026-04-28 | Erstversion — OWASP ZAP Baseline-, Full- und API-Scan-Profile; authentifizierte Scans gegen Tenant-Routing; AjaxSpider für React-SPA; SARIF-Reporting, Build-Gate, Triage. |

# NFR-015: OWASP-ZAP-Security-Scanning

## Abgrenzung zu bestehenden NFRs

| NFR | Fokus | Definiert |
|---|---|---|
| NFR-008 | Funktionale Teststrategie | **Funktionale** Tests (Unit, Integration, E2E) |
| NFR-008a | E2E-Selenium-Konventionen | Wie Selenium-Tests aufgebaut sind |
| NFR-009 | Dependency-CVE-Scanning | **Sicherheit der Dependencies** |
| NFR-014 | Nuclei — template-basiertes Vulnerability-Scanning | **Breite, schnelle** Schwachstellenprüfung |
| **NFR-015 (dieses Dokument)** | OWASP ZAP — Spider + Active/Passive Scan + API-Scan | **Tiefe** verhaltensbasierte DAST-Analyse |

NFR-014 (Nuclei) und NFR-015 (ZAP) sind **bewusst komplementär** — ein Lauf ersetzt nicht den anderen:

| Aspekt | Nuclei (NFR-014) | OWASP ZAP (NFR-015) |
|---|---|---|
| **Methodik** | Templates (Pattern-Matching) | Spider + Fuzzing + Heuristiken |
| **Geschwindigkeit** | < 5 Minuten (PR), < 30 Minuten (Nightly) | 10–30 Minuten (Baseline), 1–6 Stunden (Full) |
| **Stärke** | Bekannte CVEs, Misconfigurations, exponierte Pfade | Injection, XSS, Broken Auth, Business-Logic-Klassen |
| **Auth-Fähigkeit** | Eingeschränkt (Header-basiert) | Vollständig (Form, JSON, Script, Anti-CSRF) |
| **SPA-Rendering** | Passiv (kein JS-Rendering im PR-Profil) | AjaxSpider rendert React-SPA über Selenium |
| **Findings-Klassen** | Tausende Templates, eng abgegrenzt | OWASP Top 10, breit angelegte Risk-Klassen |

NFR-015 deckt explizit **authentifizierte** Tests gegen die Anwendung ab — inkl. Tenant-Isolation, Permission-Matrix-Verletzungen und API-Schema-Konformität.

---

## 1. Business Case

### 1.1 User Stories

**Als** Security Officer
**möchte ich** dass jede produktive Freigabe einen vollständigen DAST-Scan durchlaufen hat
**um** Klassen von Schwachstellen wie Injection, XSS oder Broken Authentication systematisch auszuschließen.

**Als** Backend-Entwickler
**möchte ich** dass die OpenAPI-Spec gegen die laufende API gescannt wird
**um** sicherzustellen, dass alle Endpunkte auch in der Implementierung den deklarierten Auth-/Tenant-Annahmen folgen.

**Als** Frontend-Entwickler
**möchte ich** dass die React-SPA durch den AjaxSpider gerendert und durchsucht wird
**um** Routen und Formulare zu erfassen, die ein klassischer HTML-Spider nicht sieht.

**Als** Product Owner Multi-Tenancy (REQ-024)
**möchte ich** dass ZAP authentifizierte Scans gegen mindestens zwei Test-Mandanten durchführt
**um** Cross-Tenant-Datenzugriffe zuverlässig zu erkennen.

**Als** Compliance-Auditor
**möchte ich** vollständige ZAP-Reports im HTML- und SARIF-Format mit Commit-Hash und Zeitstempel
**um** den Sicherheitszustand zu jedem freigegebenen Release nachweisen zu können.

### 1.2 Geschäftliche Motivation

**Tiefe vs. Breite**:
- Nuclei findet das, was als Template existiert. ZAP findet Klassen von Schwachstellen, deren konkrete Ausprägung unbekannt ist (z. B. ein neuer SQLi-Vektor in einem Custom-Endpunkt).
- OWASP Top 10 ist die international anerkannte Risiko-Taxonomie für Web-Anwendungen — ZAP deckt diese systematisch ab.

**Multi-Tenant-Pflicht**:
- REQ-024 (Mandantenverwaltung) verlangt strikte Tenant-Isolation. Diese Eigenschaft lässt sich nicht passiv ableiten, sondern nur durch explizite Tests nachweisen — und dafür braucht es authentifizierte Cross-Tenant-Scans.
- Eine versehentlich fehlende `require_permission()`-Dependency in einem neuen Endpunkt ist genau die Art von Bug, die der ZAP-Active-Scan in Kombination mit zwei authentifizierten Sessions zuverlässig erkennt.

**API-Schema-Konformität**:
- Die FastAPI-OpenAPI-Spec dokumentiert die deklarierte Schnittstelle. ZAP-API-Scan prüft, ob die Implementierung dieser Deklaration auf Sicherheitsebene folgt (Auth, Schema-Validation, Error-Handling).
- Drift zwischen Spec und Implementierung ist eine verbreitete Quelle für Information Disclosure.

**Abdeckung dynamischer SPAs**:
- React-Apps (REQ-009 Dashboard, alle Pflegemasken aus NFR-010) sind für klassische HTML-Spider nicht erreichbar, weil die Routen clientseitig gerendert werden.
- ZAP AjaxSpider startet eine echte Browser-Instanz (Chrome Headless via Selenium), klickt durch die SPA und erfasst dadurch alle erreichbaren Routen.

### 1.3 Fachliche Beschreibung

Praktisches Beispiel:

> **Szenario**: Ein neuer Endpunkt `GET /api/v1/t/{tenant_slug}/harvest/{key}` wird hinzugefügt, vergisst aber die `require_permission()`-Dependency. Authentifizierte Nutzer eines anderen Mandanten können den Endpunkt aufrufen, weil die JWT-Validierung greift, die Tenant-Autorisierung jedoch nicht.
> **Ohne NFR-015**: Der Bug bleibt unbemerkt, bis ein Mandant zufällig auf fremde Daten stößt — oder ein Angreifer ihn gezielt sucht.
> **Mit NFR-015**: ZAP führt einen authentifizierten Scan mit Session A (Mandant α) gegen Routen aus, die Session B (Mandant β) erstellt hat. Eine erfolgreiche 200-Antwort auf Cross-Tenant-Daten ist als Fail-Bedingung konfiguriert — das CI-Gate blockiert den Merge.

---

## 2. Scope & Geltungsbereich

### 2.1 Drei verpflichtende Scan-Profile

| Profil | Wann | Dauer | Ziel | Action |
|---|---|---|---|---|
| **Baseline** | Pro Merge | < 20 min | Passive-only Scan + AjaxSpider (`-j`) gegen Frontend + Backend | `zaproxy/action-baseline` |
| **API-Scan** | Pro Merge | < 15 min | OpenAPI-getriebener Scan gegen Backend | `zaproxy/action-api-scan` |
| **Full-Scan** | Nightly + Pre-Release | 1–6 h | Active + Passive + AjaxSpider, authentifiziert | `zaproxy/action-full-scan` |

**MUSS**: Alle drei Profile sind verpflichtend in CI eingebunden.

### 2.2 Was wird gescannt

| Komponente | Profil | Auth | Bemerkung |
|---|---|---|---|
| Frontend (React-SPA) | Baseline + Full | Optional (bei Full mit Session) | AjaxSpider für SPA-Routing |
| Backend (FastAPI) | API + Full | Pflicht (Full) | OpenAPI-getrieben |
| Reverse-Proxy (Traefik) | Baseline | Anonym | Header-Validierung |
| Tenant-Routing `/t/{slug}/...` | Full | Pflicht (zwei Sessions) | Cross-Tenant-Tests |
| `/api/v1/auth/...` (REQ-023) | Full | Mixed | Login-, Logout-, Refresh-Flows |
| `/api/v1/privacy/...` (REQ-025) | Full | Pflicht | DSGVO-Endpunkte mit personenbezogenen Daten |

### 2.3 Was wird ausdrücklich NICHT durch NFR-015 abgedeckt

- **Schnelles Template-Scanning** für bekannte CVEs / Misconfigurations → siehe NFR-014.
- **Source-Code-Analyse (SAST)** → außerhalb des Scopes.
- **Penetration-Testing** durch externe Auditoren — NFR-015 ergänzt manuelle Pentests, ersetzt sie aber nicht.
- **Last-/Performance-Tests** → eigenes Themengebiet.

---

## 3. Authentifizierungsstrategie

### 3.1 Test-Identitäten

**MUSS**: Drei dedizierte Testkonten existieren ausschließlich in der Staging-/CI-Umgebung:

| Login | Tenant | Rolle | Zweck |
|---|---|---|---|
| `zap-tenant-a-admin@zap.kamerplanter.example` | `zap-tenant-a` | admin | Authentifizierte Active-Scans innerhalb Mandant α |
| `zap-tenant-a-viewer@zap.kamerplanter.example` | `zap-tenant-a` | viewer | Permission-Matrix-Tests |
| `zap-tenant-b-admin@zap.kamerplanter.example` | `zap-tenant-b` | admin | Cross-Tenant-Negativtests gegen Mandant α |

**Domain-Wahl**: `@zap.kamerplanter.example` ist eine Subdomain unter der von RFC 2606 reservierten `.example`-TLD. Die ursprünglich vorgesehene `.test`-Domain wird vom Pydantic-`email-validator` als „special-use reserved name" abgelehnt (RFC 6761), sodass eine Registrierung auch über die öffentliche `/api/v1/auth/register`-Route fehlschlagen würde. Die Subdomain `zap.` macht zusätzlich klar, dass jedes Konto unter diesem Suffix ein DAST-Fixture ist.

**MUSS**: Diese Konten:
- werden über externe Test-Tooling unter `tests/security/zap-setup/` angelegt — **nicht** über produktive Backend-Module. Das Setup-Skript spricht ausschließlich gegen die öffentliche REST-API (`/api/v1/auth/register`, `/api/v1/tenants/...`),
- existieren NICHT in produktiven Umgebungen,
- bekommen ihr Passwort **pro Lauf neu erzeugt** (kryptografischer Zufall, mindestens 32 Zeichen) und reichen es über die Umgebungsvariablen `KP_ZAP_PWD_TENANT_A_ADMIN`, `KP_ZAP_PWD_TENANT_A_VIEWER`, `KP_ZAP_PWD_TENANT_B_ADMIN` an das Setup-Tooling weiter,
- werden bei jedem Re-Build der Staging-Umgebung neu angelegt; Cleanup erfolgt durch Namespace-Lifecycle, nicht durch ein dediziertes Lösch-Skript.

!!! note "Warum pro Lauf erzeugt statt als GitHub-Secret"

    Die ursprüngliche Fassung verlangte drei langlebige GitHub-Secrets. Das war
    an eine dauerhafte Staging-Umgebung gebunden, in der dieselben Konten über
    Läufe hinweg bestehen bleiben. Seit die Scans gegen einen **ephemeren
    Stack** laufen, der pro Lauf entsteht und danach abgeräumt wird, existieren
    die Konten nur für die Dauer eines Jobs — und ein langlebiges Geheimnis für
    ein Wegwerf-Konto ist Angriffsfläche ohne Gegenwert: Es liegt dauerhaft im
    Repository, muss rotiert werden, kann in Logs auftauchen und gilt nach jeder
    Log-Sichtung als kompromittiert.

    Der Zufallswert wird im Job erzeugt, sofort über `::add-mask::` bei der
    Plattform registriert, an das Setup-Skript gereicht und mit dem Runner
    verworfen. Die Schnittstelle des Setup-Tools ändert sich dadurch nicht — es
    liest weiterhin dieselben Umgebungsvariablen; nur ihre Herkunft ist eine
    andere.

    Für einen künftigen Scan gegen eine **dauerhafte** Umgebung gilt die
    ursprüngliche Regel wieder: dort überleben die Konten den Lauf, und ein
    reproduzierbares Passwort ist dann nötig.

**MUSS**: Ein Pre-Deploy-Check (Pipeline-Stufe vor jedem Prod-Release) führt eine reine **Daten-Prüfung** auf dem Prod-DB-Snapshot aus. Da Kamerplanter ArangoDB nutzt, ist die Prüfung als AQL-Query zu formulieren:

```aql
FOR u IN users
  FILTER ENDS_WITH(u.email, "@zap.kamerplanter.example")
  LIMIT 1
  RETURN u._key
```

Jedes zurückgelieferte Dokument ist ein Block-Finding und lässt das Release scheitern. Da das Setup-Tooling ausschließlich unter `tests/` lebt und nicht ins Produktiv-Image gelangt, ist dies eine reine Daten-Hygiene-Kontrolle und keine Code-Existenz-Prüfung.

### 3.2 ZAP-Auth-Konfiguration (JWT-basiert)

**MUSS**: Authentifizierte Scans nutzen den JWT-Login-Endpoint (REQ-023). JWT-Bearer-Tokens werden über ein **HttpSender-Skript** auf jeden Folgerequest gesetzt — nicht über ein klassisches Authentication-Script. Begründung: Ein Authentication-Script setzt den Header nur auf den initialen Login-Reply; ZAP-interne Spider-/Scanner-Komponenten würden ohne HttpSender-Skript anschließend ohne Bearer-Header weiterlaufen.

```javascript
// tests/security/zap-scripts/jwt-httpsender.js
// HttpSender-Script. Hängt das aktuelle Bearer-Token an jeden ausgehenden
// Request an und triggert bei 401 einen Re-Login.

var SCRIPT_TYPE = "httpsender";
var Model = Java.type("org.parosproxy.paros.model.Model");
var ScriptVars = Java.type("org.zaproxy.zap.extension.script.ScriptVars");

var LOGIN_PATH_REGEX = /\/api\/v1\/auth\/(login|refresh)$/;
var TOKEN_VAR = "kamerplanter.jwt.token";

function sendingRequest(msg, initiator, helper) {
  var url = msg.getRequestHeader().getURI().toString();
  if (LOGIN_PATH_REGEX.test(url)) {
    return; // never recurse into the login itself
  }

  var token = ScriptVars.getGlobalVar(TOKEN_VAR);
  if (token !== null && token.length > 0) {
    msg.getRequestHeader().setHeader("Authorization", "Bearer " + token);
  }
}

function responseReceived(msg, initiator, helper) {
  if (msg.getResponseHeader().getStatusCode() === 401) {
    refreshToken(helper);
  }
}

function refreshToken(helper) {
  // Calls /api/v1/auth/login with credentials provided by the GitHub-Actions
  // secret-injected env vars (KP_ZAP_EMAIL / KP_ZAP_PASSWORD), parses the
  // access_token from the JSON response, and stores it in ScriptVars.
  // Implementation details: see docs/security/zap-auth-setup.md.
}
```

**MUSS**: Das Skript liegt unter `tests/security/zap-scripts/jwt-httpsender.js` und ist in `tests/security/zap-context.xml` als HttpSender-Script registriert.
**MUSS**: Das initiale Token wird vom Setup-Skript `seed-cross-tenant.sh` (vgl. §3.3) in `ScriptVars.setGlobalVar(TOKEN_VAR, ...)` geschrieben — damit der erste Request bereits authentifiziert ist.
**MUSS**: Refresh-Token-Rotation (REQ-023) wird in `refreshToken()` abgebildet — bei `401` wird automatisch neu authentifiziert.

**Limitation — 401-Replay**: ZAPs Spider-/Scanner-Komponenten replayen einen Request, der ein `401` erhalten hat, **nicht** automatisch nach dem `refreshToken()`-Lauf. Das Skript stellt nur sicher, dass jeder *folgende* Request mit einem frischen Bearer ausgestattet wird; der ursprüngliche Request bleibt für die Findings-Auswertung als `401` sichtbar. Mitigation:

- **Token-Lebensdauer ≥ Scan-Laufzeit** — JWT-Lifetime im Login (REQ-023) wird für ZAP-Test-Identitäten so gesetzt, dass die `Full-Scan`-Maximaldauer (4 h, §5.3) zuverlässig unter dem TTL liegt. Empfehlung: 8 h Test-Token-Lifetime, ausschließlich in Staging/CI über die Auth-Service-Settings durchgesetzt.
- **Pre-Auth via Setup-Skript** — `seed-cross-tenant.sh` (§3.3) schreibt unmittelbar vor dem Scan-Start einen frischen Bearer in `ScriptVars`, damit der erste Request der Session bereits authentifiziert läuft.
- **Soft-Fail-Triage** — Findings, die ausschließlich auf einer 401-Response beruhen, werden im Triage-Workflow mit Confidence `Low` versehen und nicht als Auth-Bypass eskaliert.

**MUSS**: Die Credentials sind ausschließlich als GitHub-Secrets (`ZAP_TENANT_A_PASSWORD`, `ZAP_TENANT_B_PASSWORD`) verfügbar — keine Klartext-Credentials in Skript oder Context-XML.

### 3.3 Cross-Tenant-Negativtests

**MUSS**: Vor dem Active-Scan erstellt ein Setup-Skript reproduzierbar Daten in beiden Mandanten:

```bash
# tests/security/zap-setup/seed-cross-tenant.sh
TENANT_A_TOKEN=$(curl -s ... | jq -r .access_token)
TENANT_B_TOKEN=$(curl -s ... | jq -r .access_token)

# Resource in Tenant A erzeugen
RESOURCE_A_KEY=$(curl -s -X POST \
  -H "Authorization: Bearer $TENANT_A_TOKEN" \
  -d '{"name":"ZAP-A-Species"}' \
  "$BASE/api/v1/t/tenant-a/species" | jq -r ._key)

# Resource-Key fuer Cross-Tenant-Probing exportieren
echo "RESOURCE_A_KEY=$RESOURCE_A_KEY" >> "$GITHUB_OUTPUT"
```

**MUSS**: Eine ZAP-Passive-Rule prüft cross-tenant: Wenn der URL-Pfad `/api/v1/t/{tenant_slug}/...` einen anderen `tenant_slug` enthält als der `tenant_slug` im JWT-Payload des `Authorization`-Headers, und der Status `200`/`201` ist, wird ein High-Alert ausgelöst. Skript-Skelett:

```javascript
// tests/security/zap-scripts/cross-tenant-passive.js
// Passive-Rule-Script. Liest tenant_slug aus URL und JWT-Payload und
// raised einen High-Alert bei Mismatch + 2xx-Status.

var SCRIPT_TYPE = "passive";
var Base64 = Java.type("java.util.Base64");
var URL_TENANT_RE = /\/api\/v1\/t\/([a-z0-9-]+)\//;

function scan(helper, msg, src) {
  var url = msg.getRequestHeader().getURI().toString();
  var status = msg.getResponseHeader().getStatusCode();
  if (status !== 200 && status !== 201) return;

  var urlMatch = URL_TENANT_RE.exec(url);
  if (!urlMatch) return;
  var urlTenant = urlMatch[1];

  var auth = msg.getRequestHeader().getHeader("Authorization");
  if (!auth || auth.indexOf("Bearer ") !== 0) return;

  var tokenTenant = parseJwtTenantSlug(auth.substring(7));
  if (!tokenTenant) return;

  if (urlTenant !== tokenTenant) {
    helper.newAlert()
      .setRisk(3)            // High
      .setConfidence(2)      // Medium (header-based, not exploit-confirmed)
      .setName("Cross-Tenant Data Exposure (kamerplanter)")
      .setDescription(
        "JWT belongs to tenant '" + tokenTenant +
        "' but successfully accessed resource of tenant '" + urlTenant + "'. " +
        "Likely missing require_permission() dependency or tenant guard."
      )
      .setUri(url)
      .setEvidence("URL tenant=" + urlTenant + " ; JWT tenant=" + tokenTenant)
      .setSolution("Add require_permission(...) and tenant guard to this endpoint; verify against REQ-024 permission matrix.")
      .setCweId(284)         // Improper Access Control
      .setWascId(2)
      .setMessage(msg)
      .raise();
  }
}

function parseJwtTenantSlug(jwt) {
  var parts = String(jwt).split(".");
  if (parts.length !== 3) return null;
  try {
    var payloadJson = new java.lang.String(Base64.getUrlDecoder().decode(parts[1]));
    var payload = JSON.parse(String(payloadJson));
    return payload.tenant_slug || payload.tenant || null;
  } catch (e) {
    return null;
  }
}
```

**MUSS**: Cross-Tenant-Findings sind immer **Critical** (vgl. §5.1 Severity-Mapping) und blockieren immer den Merge.
**MUSS**: Das Skript ist in `tests/security/zap-context.xml` als Passive-Script registriert und wird in allen authentifizierten Profilen (Full-Scan + API-Scan mit Auth) aktiv.
**SOLL**: Eine Spike-Story prototypisiert das Skript gegen einen lokalen Stack und verifiziert beide Pfade (TP: tatsächlicher Cross-Tenant-Treffer; TN: Same-Tenant-Zugriff erzeugt keinen Alert) bevor das Build-Gate scharfgeschaltet wird.

**MUSS (Garden-Plan, REQ-053 §26 / WP 6.2)**: Die Plan-Mutationsrouten brauchen einen Request-Body, den der Spider nie sendet; die Passive-Rule sieht sie daher nicht. Die Nightly führt vor dem Full-Scan `scripts/security/zap_plan_cross_tenant.py` aus. Der Schritt sendet als Mandant B gegen die Site aus Mandant A (a) im URL-Raum von A (`/t/<A>/sites/<keyA>/…`) und (b) mit dem eigenen Slug, aber fremdem Site-Key (`/t/<B>/sites/<keyA>/…`). Erwartet wird jeweils 403 oder 404; alles andere ist ein Leak (Exit 1), ein 401 oder ein toter Owner-Kontroll-Request macht den Lauf ungültig (Exit 2). Abgedeckt: `PUT plan/boundary`, `POST plan/batch`, `POST plan/import`, `POST plan/place-template`, `POST plan/snapshots/{audit_key}/restore`. Ein 404/422 beim Owner-Kontroll-Request ist nur zulässig, weil ein Guard-Test (`test_zap_plan_cross_tenant.py`) beweist, dass jede Route der Liste im Backend unter `/api/v1/t/{tenant_slug}/sites/{key}/…` mit dieser Methode gemountet ist; eine umbenannte Route lässt den Guard rot werden, nicht die Nightly grün. Ein 5xx für Mandant B gilt als Fehlschlag („Isolation unbewiesen“). Die Lane bleibt advisory (kein Required Check).

### 3.4 Out-of-Scope für unauthentifizierte Scans

**MUSS**: Folgende Endpunkte sind in unauthentifizierten Profilen explizit ausgeschlossen, da sie absichtlich öffentlich sind:

- `/api/v1/auth/login`
- `/api/v1/auth/register`
- `/api/v1/auth/oauth/*`
- `/api/v1/calendar/feeds/{token}` (Token-basiert, REQ-015)
- `/health`, `/ready`

Konfiguration via `-c` (Context-File) und `-z "-config api.disablekey=false"`.

---

## 4. Scan-Profile im Detail

### 4.1 Baseline-Scan (Merge-Scan, passiv)

**MUSS**: Jeder Commit, der auf `develop` landet und die deployte Fläche berührt,
löst einen Baseline-Scan (passiv + AjaxSpider) gegen die Frontend-URL des
ephemeren Stacks aus (`.github/workflows/security-zap-postmerge.yml`, Trigger
`push`); zusammen mit dem API-Scan aus §4.2 im selben Job.

**KANN**: Ein Pull Request wird vor dem Merge gescannt, indem der Workflow per
`workflow_dispatch` mit der Pull-Request-Nummer gestartet wird — der
Checkout-Schritt löst daraus `refs/pull/<n>/merge` auf, gescannt wird also der
Pre-Merge-Stand:

```bash
gh workflow run security-zap-postmerge.yml --ref <branch> -f pull_request=<nummer>
```

**MUSS** (Betreiberentscheidung 2026-12-13, #3282): Ein so gestarteter Scan
führt Code aus dem Pull Request aus — dessen Composite Action, `zap_gate.py`
und Compose-Dateien. Deshalb gilt für ihn:

- **Kein SARIF-Upload und kein Issue.** Diese Lane lädt kein SARIF hoch, auch
  nicht bei `push` (die Entwürfe in §4.1 und §4.2 zeigen einen Upload, den der Workflow
  nicht hat). Der Job `report-findings`, der Issues öffnet, läuft nur bei
  `push`. Ein Dispatch-Scan zeigt sein Urteil über Rot/Grün des Laufs und das
  Artefakt `zap-scan-reports-pr<n>-<sha>`. Die Nuclei-Schwester lud bis #3282
  bei einem Dispatch SARIF hoch und ersetzte damit die Analyse von `develop`
  (NFR-014 §4.1).
- **Kein Docker-Hub-Login.** Der Login-Schritt läuft nur, wenn keine
  Pull-Request-Nummer übergeben wurde (`if: github.event.inputs.pull_request
  == ''`; bei `push` ist der Input `null` und gilt als leer). Vorher stand dort
  `github.event.pull_request.head.repo.fork != true` — in einem Workflow ohne
  `pull_request`-Trigger immer wahr, der Login lief also auch vor dem Checkout
  des Pull Requests. Der Scan zieht seine Docker-Hub-Images jetzt anonym
  (u. a. `curlimages/curl`; der ZAP-Scanner kommt von GHCR) — möglicherweise
  ins anonyme Pull-Limit von Docker Hub laufend; nicht gemessen.
- **Nur Ziffern als Nummer.** Der erste Schritt des Jobs lehnt eine nicht leere
  Eingabe ab, die nicht `^[0-9]+$` entspricht, bevor der Checkout daraus eine
  Ref baut.
- **Nicht auf `develop` und nicht auf einem Tag** (Betreiberentscheidung
  2026-12-13, #3289). Ein Lauf schreibt Actions-Cache-Einträge in den Scope der
  Ref, von der er gestartet wurde; `workflow_dispatch` darf den Scope des
  Default-Branch schreiben, und jede Ref liest diesen Scope (GitHub-Doku
  „Dependency caching“, Abschnitte „Restrictions for accessing a cache“ und
  „Cache access for low-trust workflow triggers“). Die Composite Action
  `./.github/actions/ephemeral-stack` kommt aus dem ausgecheckten Pull Request
  und kann jede Action einbinden, die das Cache-Token des Jobs erhält — etwa
  `actions/cache/save`. Bei `--ref develop` konnte ein Pull Request so Einträge
  hinterlegen, die `docker-publish.yml`, `release-publish.yml` und jedes
  `setup-uv` mit Cache auf `develop` und in Pull Requests wiederherstellten.
  Gemessen wurde das nicht; es folgt aus der dokumentierten Plattformregel und
  dem Workflow-Code. Der Scan-Job trägt deshalb ein Job-`if:`, das einen
  genannten Pull Request nur auf einem anderen Branch als dem Default-Branch
  zulässt; der Job `refuse-default-branch-dispatch` macht den Abbruch als roten
  Lauf sichtbar. Einen Cache, den ein anderer Branch schreibt, lesen nur Läufe
  dieses Branches und Pull Requests mit ihm als Basis — darunter aber auch
  Push-Läufe mit Secrets (`backend-guards.yml` läuft auf jedem Branch). Für den
  Aufruf heißt das: `<branch>` ist der Head-Branch des Pull Requests, wenn er
  in diesem Repository liegt (sein Autor bestimmt dort ohnehin, was läuft).
  Für einen Fork ist es ein **frischer Einweg-Branch** `scan/pr-<nummer>-<suffix>`
  von `develop`, mit neuem Suffix je Scan (`gh cache list --ref <ref>` zeigt vor
  dem Dispatch höchstens Einträge der Push-Läufe mit dem Code von `develop` —
  der Lauf von `backend-guards.yml`, den das Anlegen startet, kann einen
  setup-uv-Eintrag speichern, wenn der von `develop` verdrängt wurde). Das
  Anlegen ist ein Push und startet `backend-guards.yml`
  und `build-static-tests.yaml` mit dem Code von `develop`: erst dispatchen,
  wenn diese Läufe beendet sind, danach keinen Lauf auf dem Branch erneut
  starten; am Ende zuerst die Caches löschen
  (`gh cache delete --all --ref refs/heads/<branch>`), dann den Branch.
  Nuclei und ZAP dürfen auf demselben Branch dispatcht werden. Code aus
  einem Fork **darf nicht** auf einen Branch dieses Repositorys geschoben
  werden. Der Dispatch verwendet die Workflow-Datei von `<branch>`: Ein Branch
  oder Tag von vor #3289 trägt das Gate nicht — dieser Restpfad
  (Bedienfehler mit `actions: write`) ist dokumentiert, nicht technisch
  geschlossen.
  `scripts/check_untrusted_checkout_permissions.py` (Regel
  `untrusted-checkout-default-branch-cache`) erzwingt das Job-`if:`.

> **Restpfad, bewusst akzeptiert (Betreiberentscheidung 2026-12-13, #3282) —
> abgeleitet, nicht gemessen.** Das Überspringen des Login-Schritts entfernt,
> was er hinterlassen hätte: den Eintrag in der Docker-Konfiguration des
> Runners. Der Job referenziert `secrets.DOCKERHUB_TOKEN` aber weiterhin, und
> der Runner kann den Wert jedes Secrets, das sein Job referenziert, erhalten,
> bevor ein Schritt ausgewertet wird. Code aus dem Pull Request läuft auf
> diesem Runner mit passwortlosem `sudo` und könnte den Wert grundsätzlich aus
> dem Runner-Prozess lesen. Auslösen kann den Pfad nur, wer `actions: write`
> hat. Ihn zu schließen hieße, den Pull-Request-Scan in einen Job zu legen,
> der gar kein Secret referenziert — das wurde abgelehnt.
> `scripts/check_untrusted_checkout_permissions.py` erzwingt das Überspringen.

> **Warum kein Label-Trigger mehr (2026-09-20, Issue #1607).** Bis dahin stand
> hier „Label `security-scan`". Das Label existierte in diesem Repository
> **nicht** — die dokumentierte Aufrufform rief nichts auf, die Lane war nie
> vor einem Merge gelaufen. Und weil GitHub `pull_request: types: [labeled]`
> nicht nach Label-*Namen* filtern kann, lag die Auswahl im `if:` des Jobs,
> also *nach* dem Einreihen des Laufs: jedes beliebige Label an jedem
> beliebigen Pull Request reihte hier einen Lauf ein, der sofort übersprang.
> Gemessen über 2026-09-13T05:54Z .. 2026-09-20T16:39Z: **300 `pull_request`-Läufe,
> 278 übersprungen + 22 abgebrochen, 0 ausgeführt.** Das Label
> `security-scan` existiert seit #1607 und ist in `.github/settings.yml`
> deklariert, ist aber ein reiner **Triage-Marker** und löst nichts aus.

> **Warum nicht mehr pro Push auf jedem Pull Request (2026-08-08, Issue #1013).**
> Bis dahin lief diese Lane per `pull_request`. Über die 100 jüngsten Läufe
> gemessen: **42 abgebrochen, 53 erfolgreich, 3 fehlgeschlagen, 2 laufend**.
> Anders als die Nuclei-Lane aus #1010 (0 von 20) kommt sie mehrheitlich zu einem
> Ergebnis — der Umzug ist deshalb auf ZAP-eigenen Gründen begründet: (1) die
> 42 % Abbrüche sind die NFR-018-§1-Leersignal-Klasse auf fast jedem zweiten
> Code-PR; (2) den Abbruch verursachen Verdrängung *und* der `automerge`-Merge des
> eigenen PR, sobald die beiden *required* Checks melden — Letzteres ist durch
> kein Concurrency-Flag heilbar; (3) die Lane läuft nur vor dem Merge und
> wiederholt sich nie, sodass ein abgebrochener Lauf die OpenAPI-API-Fläche aus
> §4.2 **dauerhaft** ungescannt lässt (die Nightly spidert das Frontend und deckt
> sie nicht ab). `push: [develop]` scannt jeden gemergten Commit genau einmal.
> Beide Scans sind unauthentifiziert; die authentifizierte Tiefe (Cross-Tenant
> §3.3, Auth-Bypass §4.2) liegt ausschließlich in der Nightly (§4.3). Der Umzug
> opfert nur die *Vor-Merge-Zuordnung* anonymer Befunde — bewusste
> Abdeckungsverringerung nach NFR-018 §4, keine Reparatur; der Check war nie
> *required*. Ein „no results → fail"-Guard ist nicht nötig:
> `scripts/security/zap_gate.py` behandelt einen fehlenden/unlesbaren Report
> bereits als Fehlschlag.

!!! note "Umsetzung weicht bewusst von `zaproxy/action-baseline` ab"

    Die Implementierung in `.github/workflows/security-zap-postmerge.yml` ruft
    ZAP über `docker run` auf, nicht über die Wrapper-Action. Zwei Gründe, beide
    nicht umgehbar:

    1. **Netzwerk.** `docker-compose.security.override.yml` bindet den Stack
       absichtlich nur an `127.0.0.1` — „so a CI runner does not advertise the
       internal stack to the wider network". Ein Container erreicht das
       Loopback des Hosts nicht, und die ZAP-Actions bieten keine
       Netzwerk-Option. Die Alternativen wären, die Bindung auf `0.0.0.0`
       aufzuweichen oder ZAP ans Compose-Netz zu hängen. Letzteres ist sicherer
       und ändert nichts am Override.
    2. **Skripte.** §3.2 und §3.3 verlangen ein HttpSender- und ein
       Passive-Rule-Skript in ZAP. Die Wrapper-Actions bieten dafür keinen Weg,
       das Full-Profil bräuchte also ohnehin `docker run`; ein Mechanismus für
       beide Profile hält sie vergleichbar.

    Das ZAP-Image ist per Digest gepinnt (NFR-018 §3), nicht per `:stable`.

**MUSS**: Beide PR-Scans laufen mit `-I` (kein Abbruch bei Warnungen). Das
Urteil fällt `scripts/security/zap_gate.py` nach der Matrix aus §5.1 und dem
Confidence-Filter aus §5.2 — ZAPs eigene Exit-Codes kennen weder Severity-Stufen
noch Confidence und könnten die hier festgelegte Politik nicht abbilden. Das Gate
behandelt einen fehlenden oder strukturell unerwarteten Report als **Fehlschlag**,
nicht als „keine Findings".

Ursprünglicher Entwurf (Referenz, nicht die Implementierung):

```yaml
# .github/workflows/security-zap-postmerge.yml
name: Security — ZAP Baseline

on:
  pull_request:
    branches: [develop, main]

jobs:
  zap-baseline:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    permissions:
      contents: read
      issues: write
      security-events: write
    steps:
      - uses: actions/checkout@v4

      - name: Spin up ephemeral stack
        run: docker compose -f docker-compose.ci.yml up -d

      - name: Wait for stack
        run: ./scripts/wait-for-stack.sh http://localhost:5173 60

      - name: ZAP Baseline Scan
        uses: zaproxy/action-baseline@v0.13.0
        with:
          target: "http://localhost:5173"
          cmd_options: "-a -j -m 5 -T 15"
          allow_issue_writing: true
          fail_action: true

      - name: Upload SARIF
        if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: report_sarif.sarif
          category: zap-baseline
```

**MUSS**: Die Scan-Phase des Baseline-Profils bleibt unter 20 Minuten (§5.3). Das Job-Timeout (45 min) in `security-zap-postmerge.yml` umschließt zusätzlich den Stack-Build und den API-Scan aus §4.2 und ist ein Runner-Schutz-Ceiling, nicht das Per-Scan-Budget.

### 4.2 API-Scan (Merge-Scan, OpenAPI-getrieben)

**MUSS**: Im selben Merge-Scan-Job wie §4.1 (Trigger `push` auf `develop`; on demand auch vor dem Merge per `workflow_dispatch` mit Pull-Request-Nummer, siehe §4.1) läuft ein OpenAPI-getriebener API-Scan gegen die laufende Backend-Spec. Er ist die **einzige** systematische Abdeckung jeder in OpenAPI deklarierten Route — die Nightly (§4.3) spidert das Frontend und deckt ihn nicht ab; das Restfenster ist einen Merge breit. Referenz-Entwurf:

```yaml
- name: Generate OpenAPI from running API
  run: curl -s http://localhost:8000/api/v1/openapi.json -o openapi.json

- name: ZAP API Scan
  uses: zaproxy/action-api-scan@v0.9.0
  with:
    target: "openapi.json"
    format: openapi
    cmd_options: "-a -j -T 15"
    fail_action: true
```

**MUSS**: Der API-Scan deckt ausschließlich Routen ab, die in der OpenAPI deklariert sind. Routen, die in der Implementierung existieren, aber nicht in OpenAPI auftauchen, bilden eine eigene Finding-Class (siehe §4.4).

#### Rate-Limits im Scan-Stack

**MUSS**: Der Scan-Stack (`docker-compose.e2e.yml` + `docker-compose.security.override.yml`) hebt die Rate-Limits **jeder** Route an, die der anonyme Merge-Scan vor dem Limiter erreicht. Die Budgets der Anwendung sind pro Client-Adresse für einen Menschen bemessen; ZAP ist eine Adresse mit Hunderten Payloads pro Route und Minute (lokal gemessen am 2026-10-12: bis 466/min auf `/auth/register`, 123/min auf `/privacy/email-change/revert`). Ein erschöpftes Budget lässt die Antwort mitten in einer Probe-Serie zwischen dem Status des Handlers und `429` wechseln, und ZAPs differenzielle Regeln lesen diesen Wechsel als Wirkung des Payloads.

> **Gemessener Anlass (#2248).** Regel 40018 meldete „SQL Injection“ auf `POST /api/v1/privacy/email-change/revert` (Run 38123811759, Evidenzzeile `(429 Too Many Requests)`). Die Route hasht das Token vor jedem Lookup und fragt ArangoDB mit Bind-Variablen ab; SQL ist nicht erreichbar. Der Mechanismus: der 429-Body ist konstant, jeder 401-Body trägt eine frische `error_id`. ZAPs Boolean-Zweig („Original == AND-wahr == AND-falsch, OR-wahr weicht ab“) ist deshalb genau dann erfüllt, wenn das Zeitfenster des Limiters zwischen der AND-falsch- und der OR-wahr-Probe zurückspringt. Ein lokaler Nachbau dieses Quartetts gegen den Scan-Stack ergab die Alarmform `(429, 429, 429, 401)` bei `10/minute` und keine einzige Gleichheit Original == AND-wahr beim angehobenen Budget.

**MUSS**: Die Anhebung lebt **nur** in `docker-compose.security.override.yml`. Weder der Basisdienst in `docker-compose.e2e.yml` noch der Helm-Chart noch die Defaults in `app/config/settings.py` ändern sich; der Scan-Stack misst kein Rate-Limit-Verhalten. Ausnahme ist `RATE_LIMIT_DEVICE_PAIRING_REDEEM`: das Nuclei-Template `kamerplanter-device-pairing-bruteforce` prüft dessen 429 auf genau diesem Stack (NFR-014), und die Adress-Sperre (423 nach fünf Fehlversuchen) lässt die Antwort unabhängig vom Limit wechseln — dort bleibt die genehmigte Zeile in `tests/security/zap-api-rules.tsv` die Antwort.

**MUSS**: `src/backend/tests/unit/guards/test_scan_stack_rate_limits.py` verlangt für jedes Limit, das ein Routen-Decorator anwendet, eine Entscheidung: angehoben (mit gemessener Begründung) oder bewusst auf Produktionswert (mit gemessener Begründung). Er prüft außerdem, dass jeder angehobene Schlüssel ein echtes `Settings`-Feld trifft (ein vertippter Schlüssel würde still ignoriert), dass das Budget das Zehnfache des gemessenen Scan-Peaks übersteigt und dass die Anhebung nirgends außerhalb der Scan-Schicht steht.

**Grenze**: Limits, die keine Einstellung sind (`_TERMS_RATE_LIMIT` / `_TERM_RATE_LIMIT` des öffentlichen Glossars, als Konstanten in `glossar/public_router.py`), lassen sich im Scan-Stack nicht anheben; Run 38123811759 verzeichnete auch auf `/public/glossary/terms` ein 429. Ebenso bleibt die Login-Sperre (423) ein Wechsel, den kein Rate-Limit beeinflusst.

#### Auth-Bypass-Detection (zwei Pässe)

**MUSS**: Der API-Scan im **Full-Profil** (Nightly) läuft gegen jede authentifiziert deklarierte Route **zweimal**:

1. **Authentifizierter Pass** — mit gültigem Bearer-Token via HttpSender-Skript (§3.2). Erwartete Status-Klasse: `2xx` für GET / List / Detail, `2xx`/`4xx` (Validation) für POST.
2. **Anonymer Pass** — derselbe Request ohne `Authorization`-Header. Erwartete Status-Klasse: `401`/`403`.

**MUSS**: Findings-Logik:

| Anonymer Status | Authentifizierter Status | Klassifikation | Severity |
|---|---|---|---|
| `200` / `201` | `200` / `201` | **Auth-Bypass** — authentifizierter Endpunkt liefert ohne Bearer eine erfolgreiche Antwort. | **Critical** (§5.1 Eskalation) |
| `200` / `201` | `401` / `403` | Möglicher Spec-Drift: Endpunkt ist als auth-pflichtig deklariert, in der Realität aber öffentlich. | Medium |
| `401` / `403` | `200` / `201` | Erwarteter Default — kein Finding. | — |
| `401` / `403` | `401` / `403` | Token ist abgelaufen oder fehlerhaft — Lauf wird verworfen. | Job-Diagnose |

**MUSS**: Die Implementierung nutzt entweder zwei `action-api-scan`-Steps mit unterschiedlichen Context-Files (`zap-context-auth.xml` / `zap-context-anon.xml`) oder ein eigenes Active-Rule-Skript, das pro Route den anonymen Variant-Request schickt. Beide Pfade sind zulässig — die Wahl wird in `docs/security/zap-auth-bypass-impl.md` (Phase 3) festgelegt.

**MUSS**: Routen, die in §3.4 als „Out-of-Scope für unauthentifizierte Scans" markiert sind (`/auth/login`, `/auth/register`, `/auth/oauth/*`, `/calendar/feeds/{token}`, `/health`, `/ready`), werden vom anonymen Pass ausgeschlossen.

### 4.3 Full-Scan (Nightly, authentifiziert, AjaxSpider)

**MUSS**: Täglich läuft `zaproxy/action-full-scan` gegen Staging mit aktivem AjaxSpider:

```yaml
# .github/workflows/security-zap-nightly.yml
on:
  schedule:
    - cron: "0 1 * * *"   # 02:00 Europe/Berlin (winter) — 60 Min nach NFR-014 Nuclei-Nightly, damit Nuclei zuerst läuft
  workflow_dispatch:

jobs:
  zap-full-scan:
    runs-on: ubuntu-latest
    timeout-minutes: 360
    permissions:
      contents: read
      issues: write
      security-events: write
    steps:
      - uses: actions/checkout@v4

      - name: Seed cross-tenant data
        env:
          TENANT_A_PASSWORD: ${{ secrets.ZAP_TENANT_A_PASSWORD }}
          TENANT_B_PASSWORD: ${{ secrets.ZAP_TENANT_B_PASSWORD }}
          BASE: ${{ secrets.STAGING_BASE_URL }}
        run: ./tests/security/zap-setup/seed-cross-tenant.sh

      - name: ZAP Full Scan (authenticated, AjaxSpider on)
        uses: zaproxy/action-full-scan@v0.12.0
        with:
          target: ${{ secrets.STAGING_BASE_URL }}
          # Auth-Header + HttpSender-/Passive-Skripte werden zentral
          # in tests/security/zap-context.xml registriert. Replacer- oder
          # Token-Konfiguration NICHT als CLI-Override — siehe §3.2 / §3.3.
          cmd_options: >-
            -a
            -j
            -m 15
            -T 15
            -n /zap/wrk/tests/security/zap-context.xml
          fail_action: true
          allow_issue_writing: true

      - name: Upload SARIF
        if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: report_sarif.sarif
          category: zap-nightly

      - name: Archive HTML report
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: zap-full-${{ github.sha }}
          path: |
            report_html.html
            report_md.md
            report_json.json
            report_sarif.sarif
          retention-days: 365
```

**MUSS**: Der Full-Scan läuft mit:
- **AjaxSpider aktiviert** (`-j` in der ZAP-Action-CLI) für SPA-Coverage
- **Authentifizierung gegen mindestens zwei Tenant-Identitäten**
- **Kontext-Datei** `tests/security/zap-context.xml` mit Excludes (siehe §3.4)

### 4.4 Spec-Drift-Detection (eigenes Finding)

**SOLL**: Ein zusätzlicher Job vergleicht die von ZAP gespiderten Routen mit der OpenAPI-Spec. Routen, die nicht in OpenAPI dokumentiert sind, werden als Medium-Finding gemeldet.

---

## 5. Akzeptanzkriterien & Build-Gate

### 5.1 Severity-Schwellen

**MUSS**: ZAP-Risk-Level werden strikt 1:1 auf das Severity-Modell aus NFR-014 gemappt; **Critical** entsteht ausschließlich durch explizite Eskalations-Regeln, da ZAP von Haus aus nur drei Risiko-Stufen kennt:

| ZAP Risk | Severity (NFR-Modell) | PR-Gate | Nightly | Aktion |
|---|---|---|---|---|
| **High** | High | Block | Block + Issue | PR-Merge unmöglich, 7 Tage SLA |
| **Medium** | Medium | Warn | Warn + Issue | Triage in 7 Tagen |
| **Low** | Low | Info | Info | Backlog |
| **Informational** | Info | Sammeln | Sammeln | Reine Inventarisierung |

**Critical-Eskalation** — Findings folgender Klassen werden unabhängig vom ZAP-Risk auf **Critical** angehoben und blockieren immer (auch im Nightly):

| Eskalations-Regel | Quelle | Begründung |
|---|---|---|
| Cross-Tenant-Treffer | `cross-tenant-passive.js` (§3.3) | REQ-024-Bruch — direkter Datenleak zwischen Mandanten |
| Auth-Bypass auf authentifiziertem Endpunkt | API-Scan, Status `200` ohne Bearer | Vollständiger Schutzverlust |
| JWT-Leak in Response-Body / URL / Header | passive-Rule + NFR-014 `kamerplanter-jwt-leak.yaml` | Session-Hijacking-Vektor |

### 5.2 Confidence-Filter

**MUSS**: Der Build-Gate scheitert nur bei Findings mit Confidence ≥ `Medium`. Findings mit Confidence `Low` oder `Falsche Positive (FP)` sind reine Warnings.

### 5.3 Performance-Schwellen

**MUSS**: Profile-Laufzeiten:

| Profil | Max. Laufzeit | Verhalten bei Überschreitung |
|---|---|---|
| Baseline (PR) | 20 min | Job-Timeout, Fail |
| API-Scan (PR) | 15 min | Job-Timeout, Fail |
| Full-Scan (Nightly) | 4 h (`timeout-minutes: 240`) | Soft-Fail, Issue mit Diagnose-Links |

Die 4 h sind das **Ceiling** des Jobs, nicht das Budget des Scans. Das Budget
muss der Scan selbst tragen, sonst schreibt er keinen Report und der Job liefert
kein Urteil: `-m 15` begrenzt traditionellen und AjaxSpider (je 15 min), `-T 15`
den ZAP-Start und das Leeren des Passiv-Scan-Rückstands, die Active-Scan-Grenze
(60 min) setzt `tests/security/zap-setup/zap_hooks.py` über die ZAP-API
(`ascan/setOptionMaxScanDurationInMins`) — `zap-full-scan.py` hat dafür keinen
Schalter, und `-T` bindet **nur** ZAP-Start und Passiv-Scan-Wartezeit (bei
Überschreitung bricht das Warten ab, der Report wird trotzdem geschrieben). Ein Scan,
der das Budget erreicht, beendet den Active Scan, schreibt den Report und läuft
in die Severity-Policy (§5.1); erst das Job-Timeout wäre der Soft-Fail dieser
Tabelle.

### 5.4 Time-to-Patch SLAs

| Severity | SLA | Verantwortlich |
|---|---|---|
| Critical / Cross-Tenant | 24 Stunden | Maintainer + Security-Officer |
| High | 7 Tage | Verantwortliches Team |
| Medium | 30 Tage | Reguläres Sprint-Backlog |
| Low | Best-Effort | Backlog |

---

## 6. Triage & Findings-Management

### 6.1 ZAP-Rules-Tuning

**MUSS**: Regelanpassungen werden ausschließlich in `tests/security/zap-rules.tsv` und `tests/security/zap-api-rules.tsv` versioniert:

```tsv
# tests/security/zap-rules.tsv
# Format: <PluginID> <THRESHOLD> <Confidence> <Note>
# Nur IGNORE wird ausgewertet (siehe unten); Confidence ∈ {LOW, MEDIUM, HIGH}
10038	IGNORE	HIGH	# expires 2026-12-31 — approved by security-officer (2026-02-14) scope=.* CSP-Report-Only — bewusst gewaehlt fuer Migrationsphase
10054	IGNORE	HIGH	# expires 2026-12-31 — approved by security-officer (2026-02-14) scope=/api/v1/auth/ Cookie-Same-Site auf "Lax" — bewusst gesetzt fuer OAuth-Redirects
```

**MUSS**: Jede `IGNORE`-Regel hat ein Ablaufdatum, einen Genehmiger und dessen Genehmigungsdatum als Kommentar: `# expires 2026-12-31 — approved by security-officer (2026-01-05)`. Aus Genehmigungs- und Ablaufdatum folgt die Laufzeit, und die 12-Monats-Grenze (366 Tage) ist damit **ohne Uhr** prüfbar — eine Zeile, die die Prüfung heute besteht, besteht sie für immer. Eine von `date.today()` abgeleitete Laufzeit hätte eine Kalenderabhängigkeit in eine required Lane gebracht.

**MUSS**: Jede `IGNORE`-Regel trägt zusätzlich **genau ein** `scope=<URL-Regex>` im Note-Feld — genau eines, weil die Notiz Fliesstext ist und der erste Treffer gewinnt; eine Notiz, die `scope=.*` nur erwähnt, während sie etwas anderes begründet, würde die Regel überall abschalten. Es gibt keinen impliziten Standard: eine regelweite Unterdrückung wird als `scope=.*` ausgeschrieben. Der Gate verwirft nur die *Instanzen*, deren URL passt — ein Fund derselben Regel an einer anderen URL blockiert weiterhin. Der Ausdruck wird mit `re.search` geprüft und ist damit **nicht verankert**: `scope=/api/v1/auth/` deckt jeden längeren Pfad darunter mit ab. Wo das zählt, gehört `^…$` gegen die vollständige URL hinein.

**MUSS**: Als THRESHOLD wird **nur `IGNORE`** ausgewertet. ZAPs Vokabular kennt zusätzlich `PASS`, `INFO`, `WARN` und `FAIL` (nicht dagegen `OFF`), aber ZAP liest diese Dateien nicht mehr und `zap_gate.py` implementiert keine Schwellwert-Überschreibung — die Severity-Policy steht in §5.1/§5.2 und im Gate selbst. Eine `WARN`- oder `FAIL`-Zeile wäre also wirkungslos; der Gate **weist sie mit Meldung zurück**, statt sie stumm zu übergehen. Das obige Beispiel führte bis 2026-09-14 eine solche Zeile (`40012 WARN HIGH`) und hätte damit genau diese Erwartung erzeugt.

**SOLL**: Abgelaufene IGNORE-Einträge führen in CI zunächst zu einem Warning, nach 30 Tagen zu einem Fail.

!!! warning "Kein `rules_file_name` / `cmd_options: -c` in den Referenz-Designs"

    Die §4-Blöcke führten bis 2026-09-14 `rules_file_name:` auf den `zaproxy/action-*`-Schritten.
    Die Action reicht die Datei als `-c` an dasselbe `zap-api-scan.py` weiter, und ein nicht
    leerer `config_dict` ersetzt dort `API-Minimal` durch `Default Policy` (§6.1). Wer ein
    Referenz-Design abschreibt, hätte damit genau die Ausweitung wieder eingebaut, die §6.1
    ausschließt. Die Regeldateien gehen ausschließlich an `zap_gate.py --rules`;
    `tests/unit/guards/test_zap_rule_suppressions.py` weist beide Schlüssel in jedem
    ZAP-Workflow zurück.

**Wer die Dateien liest (Stand 2026-09-14, #1376/#1389).** Beide Dateien werden **ausschließlich** von `scripts/security/zap_gate.py` über `--rules` gelesen und **nicht** per `-c` an die ZAP-Wrapper übergeben. Grund, gemessen an `/zap/zap-api-scan.py` im digest-gepinnten Image:

```python
scan_policy = 'API-Minimal'
if config_dict:
    scan_policy = 'Default Policy'
    zap.ascan.enable_all_scanners(scanpolicyname=scan_policy)
```

Der erste Eintrag — gleich welcher — ersetzt damit die 23-Regeln-Policy `API-Minimal` durch den vollständigen aktiven Regelsatz, und die einzige Form, die ZAP ausdrücken kann, ist `alertthreshold='OFF'` für die gesamte Ziel-URL-Menge. Beides ist eine Nebenwirkung, die in der Zeile nicht steht. `zap-baseline.py` (kein Active Scan) und `zap-full-scan.py` (immer `Default Policy`) wären davon nicht betroffen; ihnen wird `-c` trotzdem nicht übergeben, damit die Unterdrückung profilübergreifend **eine** Implementierung hat.

Durchgesetzt von `src/backend/tests/unit/guards/test_zap_rule_suppressions.py` (Dateiformat, Genehmiger, Abwesenheit von `-c`/`-u` in beiden Workflows) und `test_zap_gate.py` (Verhalten des Gates, inklusive Gnadenfrist und Instanz-Scoping). Beide laufen in der **required** Lane `Write-route and tree guards`; `backend.yml` ist pfadgefiltert und beratend und hätte eine abgelaufene Unterdrückung rot gemeldet, ohne den Merge zu verhindern. Die Gnadenfrist aus dem vorstehenden **SOLL** ist damit implementiert; davor brach `zap_gate.py` den Build am Tag nach dem Ablauf ab.

### 6.2 Triage-Workflow

```
┌──────────────────────────────────────────────────────────────────┐
│  Nightly-Scan findet neues High-Finding                          │
└──────────────────┬───────────────────────────────────────────────┘
                   │
         ┌─────────▼──────────┐
         │  GitHub-Issue      │  ── Label: security, zap, severity-XX, owasp-top10-AXX
         │  automatisch       │  ── Body: Plugin-ID, URL, Evidence,
         │  geöffnet          │           Reproduktionspfad, HAR-Auszug
         └─────────┬──────────┘
                   │
         ┌─────────▼──────────┐
         │  Security-Owner    │  ── Confirms TP / FP
         │  triagiert         │  ── Bei FP: tsv-PR mit Begründung
         │  innerhalb 24 h    │  ── Bei TP: Fix-Branch
         └─────────┬──────────┘
                   │
         ┌─────────▼──────────┐
         │  Re-Scan           │  ── Issue schliesst automatisch,
         │                    │     wenn Finding nicht mehr auftritt
         └────────────────────┘
```

**MUSS**: Alle Issues haben Pflicht-Label `security`, `zap`, `severity-{critical|high|medium|low}` und `owasp-top10-A0X`.

### 6.3 Korrelation mit anderen Quellen

**SOLL**: Findings werden mit GitHub Code Scanning (SARIF aus NFR-014 + NFR-015) automatisch dedupliziert. Doppelte Detections (z. B. Nuclei meldet `exposures/files/env-file` und ZAP meldet `Information Disclosure - Suspicious Comments`) werden zusammengeführt.

---

## 7. Reporting & Aufbewahrung

### 7.1 Artefakt-Aufbewahrung

| Artefakt | Aufbewahrungsfrist | Speicherort |
|---|---|---|
| Baseline-SARIF (PR) | 90 Tage | GitHub Code Scanning + Artifacts |
| API-Scan-JSON (PR) | 90 Tage | GitHub Actions Artifacts |
| Full-Scan-HTML (Nightly) | 365 Tage | S3-Bucket + GitHub Code Scanning |
| Full-Scan-SARIF (Nightly) | 365 Tage | GitHub Code Scanning |
| Konsolidierter Markdown-Report | 365 Tage | S3 + `#security-alerts` |

**MUSS**: Reports werden mit `commit_sha`, `run_id`, `timestamp`, `target_url` und `tenant_context` getaggt.

### 7.2 KPIs

**SOLL**: Monatlicher Security-KPI-Report mit folgenden Metriken — gemeinsam mit NFR-014:

| Metrik | Zielwert |
|---|---|
| Offene High/Critical-Findings (ZAP) | 0 |
| Cross-Tenant-Findings | 0 (immer Block) |
| Mean-Time-to-Patch High (ZAP) | < 7 Tage |
| Anteil OpenAPI-Drift-Findings | < 5 % aller Routen |
| Anteil aktiver IGNORE-Regeln im tsv | trendbeobachtet |
| Anteil abgelaufener IGNORE-Regeln | 0 |

---

## 8. Akzeptanzkriterien

### Definition of Done

- [ ] **Profile**
    - [ ] `.github/workflows/security-zap-postmerge.yml` läuft auf jedem Merge nach `develop`, der die deployte Fläche berührt (§4.1), und on demand per `workflow_dispatch -f pull_request=<nummer>`
    - [ ] `.github/workflows/security-zap-api.yml` läuft auf jedem PR
    - [ ] `.github/workflows/security-zap-nightly.yml` läuft täglich gegen Staging
    - [ ] Pre-Release-Workflow startet Full-Scan zusätzlich on-demand
- [ ] **Authentifizierung**
    - [ ] Drei Test-Identitäten existieren in Staging-Seed
    - [ ] JWT-Login-Skript ist in `tests/security/zap-scripts/` versioniert
    - [ ] Refresh-Token-Rotation ist im Auth-Skript abgebildet
    - [ ] Cross-Tenant-Setup-Skript ist in `tests/security/zap-setup/` versioniert
    - [ ] Custom-Rule für Cross-Tenant-Detection meldet 200-Antworten als High
- [ ] **AjaxSpider**
    - [ ] Full-Scan startet AjaxSpider mit Chrome-Headless
    - [ ] Mindestens 95 % der React-Routen werden vom AjaxSpider erfasst
- [ ] **Reporting**
    - [ ] SARIF wird in GitHub Code Scanning hochgeladen
    - [ ] HTML/JSON/MD-Reports werden 365 Tage in S3 archiviert
    - [ ] PR-Annotations sind im Diff sichtbar
- [ ] **Tuning**
    - [ ] `tests/security/zap-rules.tsv` und `zap-api-rules.tsv` existieren
    - [ ] Jede IGNORE-Regel hat Ablaufdatum + Begründung + Freigabe
    - [ ] Abgelaufene IGNORE-Einträge werden vom CI ge-warnt
- [ ] **Triage**
    - [ ] Nightly-Findings öffnen automatisch GitHub-Issues mit Pflicht-Labels
    - [ ] Security-Owner-Rotation ist im Repo dokumentiert
- [ ] **SLAs**
    - [ ] Critical/Cross-Tenant: 24 h Patch-SLA dokumentiert
    - [ ] High: 7 Tage Patch-SLA dokumentiert
- [ ] **Performance**
    - [ ] Baseline-Scan ≤ 20 min
    - [ ] API-Scan ≤ 15 min
    - [ ] Full-Scan ≤ 6 h
- [ ] **Spec-Drift**
    - [ ] Spec-Drift-Job vergleicht ZAP-Spider-Routen mit OpenAPI
    - [ ] Drift-Findings werden als Medium-Finding gemeldet
- [ ] **Dokumentation**
    - [ ] `docs/security/zap-triage.md` enthält Triage-Workflow ausführlich
    - [ ] `docs/security/zap-auth-setup.md` beschreibt JWT-Auth-Skript-Anpassungen
    - [ ] `docs/security/zap-cross-tenant-tests.md` dokumentiert Negativtest-Konzept

---

## 9. Abhängigkeiten

### 9.1 Technische Abhängigkeiten

| Abhängigkeit | Typ | Beschreibung |
|---|---|---|
| **NFR-007** (Betriebsstabilität) | Voraussetzung | Staging-Umgebung muss reproduzierbar deploybar sein |
| **NFR-008** (Teststrategie) | Ergänzung | NFR-015 ist Stufe „Security DAST" in der Test-Pyramide |
| **NFR-008a** (E2E-Selenium) | Ergänzung | AjaxSpider nutzt Chrome-Headless analog zur E2E-Selenium-Konfiguration |
| **NFR-009** (Dependency-Management) | Ergänzung | NFR-009 prüft Dependency-CVEs, NFR-015 prüft Anwendungssicherheit |
| **NFR-014** (Nuclei) | Komplementär | Nuclei: Breite + Speed; ZAP: Tiefe + Auth |
| **REQ-023** (Authentifizierung) | Voraussetzung | Login-Endpoint und JWT-Schema sind Voraussetzung für authentifizierte Scans |
| **REQ-024** (Mandantenverwaltung) | Voraussetzung | Tenant-Routing und Permission-Matrix sind Voraussetzung für Cross-Tenant-Tests |
| **GitHub Actions** | Infrastruktur | Workflow-Runner, SARIF-Upload, Code Scanning |
| **S3-Bucket** `kamerplanter-security-reports` | Infrastruktur | Langzeit-Archivierung Full-Scan-Reports |
| **Skaffold / docker-compose.ci.yml** | Infrastruktur | Ephemeral-Stack für PR-Gate |

### 9.2 Externe Abhängigkeiten

| Abhängigkeit | Typ | Risiko | Mitigation |
|---|---|---|---|
| **OWASP ZAP** | Open-Source-Tool | Tool wird nicht mehr gepflegt | ZAP ist OWASP-Flagship-Projekt; alternativ self-hosted Mirror |
| **`zaproxy/action-baseline/api-scan/full-scan`** | GitHub Action | Action-Repo verschwindet | Direkter Aufruf des Docker-Images `ghcr.io/zaproxy/zaproxy` |
| **GitHub Code Scanning** | SaaS | Dienstausfall blockiert PR-Annotations | Lokale SARIF-Auswertung als Fallback |
| **Chrome Headless (AjaxSpider)** | Browser-Engine | Browser-Update bricht Spider | Pinning der Chrome-Image-Version analog NFR-008a |

---

## 10. Risiken bei Nicht-Einhaltung

| Risiko | Auswirkung | Wahrscheinlichkeit | Mitigation |
|---|---|---|---|
| **Cross-Tenant-Datenleak (REQ-024 Bruch)** | Mandant α sieht Daten von Mandant β → DSGVO-Vorfall, Vertrauensschaden, regulatorische Sanktionen | Mittel | Cross-Tenant-Custom-Rule, zwei-Identitäten-Setup, automatisches PR-Block |
| **Injection-Schwachstellen in Custom-Endpunkten** | RCE, SQL-Injection, NoSQL-Injection → Vollkompromittierung | Mittel | Active-Scan im Full-Profil mit OWASP-Top-10-Coverage |
| **XSS in React-SPA** | Session-Hijacking, JWT-Diebstahl, Phishing innerhalb der Anwendung | Mittel | Baseline-Scan + AjaxSpider-Coverage, CSP-Pflicht aus NFR-014 |
| **Broken Auth / Auth Bypass** | Ungeprüfte Endpunkte erlauben Zugriff ohne JWT-Validierung | Hoch | API-Scan gegen OpenAPI mit authentifizierten und unauthentifizierten Sessions |
| **Spec-Drift API ↔ Implementierung** | Endpunkte existieren in der Implementierung, aber nicht in OpenAPI → Schatten-API | Hoch | Spec-Drift-Job (§4.4), automatische Findings |
| **Falsch konfigurierte Cookies (REQ-023 RefreshToken)** | Refresh-Token wird ohne `HttpOnly`/`Secure`/`SameSite` ausgeliefert → Session-Hijacking | Mittel | Baseline-Cookie-Rules, Active-Rule für Cookie-Flags |
| **Veraltete IGNORE-Regeln** | Reale Findings werden ohne neue Bewertung dauerhaft unterdrückt | Mittel | Pflicht-Ablaufdaten in tsv, Karenz-CI-Job |
| **Performance-Drift (Full-Scan zu langsam)** | Nightly läuft nicht zuverlässig durch, Findings altern | Niedrig | Performance-Schwellen + Soft-Fail-Issue mit Diagnose |

---

**Dokumenten-Ende**

**Version**: 1.1
**Status**: Genehmigt
**Letzte Aktualisierung**: 2026-04-28
**Review**: Genehmigt
**Genehmigung**: Genehmigt (2026-06-11)
