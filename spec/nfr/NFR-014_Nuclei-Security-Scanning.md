---
ID: NFR-014
Titel: Nuclei-Security-Scanning — Template-basierte Schwachstellenprüfung Frontend & Backend
Kategorie: Sicherheit / Qualitätssicherung
Unterkategorie: DAST, Vulnerability-Scanning, Template-basierte Erkennung
Fokus: Beides (Zierpflanze & Nutzpflanze)
Technologie: Nuclei (ProjectDiscovery), GitHub Actions, SARIF, OpenAPI
Status: Genehmigt
Priorität: Hoch
Version: 1.15
Autor: QA / Security Engineering
Datum: 2026-04-28
Tags: [security, dast, nuclei, vulnerability-scanning, cve, misconfiguration, exposures, ci-gate, sarif]
Abhängigkeiten: [NFR-007, NFR-008, NFR-008a, NFR-009, NFR-015]
Betroffene Module: [src/backend, src/frontend, helm, .github/workflows]
---

### Changelog

| Version | Datum | Änderungen |
|---------|-------|-----------|
| 1.15 | 2026-12-30 | §4.3: Der OpenAPI-Scan lässt `POST /api/v1/tenants/{tenant_slug}/leave` aus. Im Lauf 52628708251 verließ der Fixture-Nutzer darüber nach 17 Sekunden den eigenen Tenant (17 statt mindestens 1 300 Tenant-2xx). |
| 1.14 | 2026-12-14 | §4.1: Die Regel `publishing-job-restores-actions-cache` erfasst auch Jobs mit Schreibrecht auf `checks`, `statuses`, `security-events` oder `actions` (#3290): Code, der aus einem womöglich untergeschobenen Cache-Eintrag gebaut wurde oder läuft, darf kein Token halten, mit dem er ein Urteil meldet — Check-Run, Commit-Status, SARIF, Cache-Löschung oder Dispatch. Dafür meldet in `e2e-nightly.yml` ein eigener `report`-Job ohne Cache die Check-Runs `E2E nightly — <profile>`; der Job `e2e` ist nur noch lesend. Der Inhalt des Berichts bleibt das JUnit-XML dieses Jobs: Die Regel verfolgt keine Artefakte. `issues`, `pull-requests` und `discussions` zählen weiterhin nicht. Offen: Der wiederverwendbare Trivy-Workflow (`build-static-tests.yaml`, Job `security`, `security-events: write`) stellt die Trivy-DB per Default aus dem Actions-Cache wieder her (`aquasecurity/trivy-action` `cache: 'true'`); der Guard liest wiederverwendbare Workflows nicht. |
| 1.13 | 2026-12-13 | §2.3/§4.1/§4.3: Der OpenAPI-Scan des Merge-Scans liest seine Fixtures und läuft **authentifiziert** (Betreiberentscheidung 2026-12-13, #3273). `required_openapi_params.yaml` steht in Nucleis `var:`-Form (`name=value`); die flache Map davor las Nuclei v3.11.1 kommentarlos als nichts, jeder Durchgang prüfte den Platzhalter-Tenant `string`. Das Token des Fixture-Nutzers geht per `-H <datei>` mit, weil Nuclei aus dem `BearerAuth`-Schema des Dokuments keinen Header erzeugt; der Scan-Stack stellt Zugriffstoken auf 60 Minuten. Positivkontrolle je Durchgang: 2xx-Antworten auf Tenant-Routen aus dem Request-Zähler des Backends und ein nach dem Durchgang noch gültiges Token. Seeding-Schritt mit eigenem Limit, das Token wird aus allen archivierten Ausgaben geschwärzt, Nucleis Platzhalter-Tenant `string` gehört vor dem Scan einem zweiten Nutzer; Messwerte der ersten authentifizierten Läufe (49154676008, 49158461390): Der schnelle Durchgang erreichte 2 632 bzw. 2 610 Tenant-2xx bei null 401, der zeitbasierte 271 bzw. 296; die Token-Probe antwortete beide Male 200. Bei `-rate-limit 120` staute sich das Backend jedoch wieder (5,2 % Fehler im ersten Lauf, Budgetüberschreitung im zweiten). Daher läuft der schnelle Durchgang jetzt mit `-rate-limit 75` und einem Budget von 1800 s (Schritt-Limit 22 → 32 Minuten); das Job-Limit steigt von 55 auf 69 Minuten. Die Reach-Untergrenzen liegen bei 1 300 (schnell) und 135 (zeitbasiert). Der Verifikationslauf 49163006923 misst Rate und Budget: 1 462 s, keine Fehler, keine Schlange. Er zeigt aber auch, dass der Fuzzer den Tenant eines Leads per `PATCH /tenants/{slug}` umbenennt und ihn damit verliert (9 Tenant-2xx, Probe 403). Daher scannt der Fixture-Nutzer jetzt als `grower` ohne Admin-Scope in einer Organisation, die ein zweiter Nutzer besitzt (Betreiberentscheidung „Grower statt Lead“). Verwaltungs- und Lead-Routen prüft der Scan nur noch als Abweisung. Eine 403 der Probe nennt jetzt ihre Ursache. Die Reach-Untergrenzen bestätigt der nächste Lauf. |
| 1.12 | 2026-12-13 | §4.1: Die Vorbedingung für den Einweg-Branch eines Fork-Scans ist genauer gefasst: `gh cache list --ref <ref>` zeigt vor dem Dispatch höchstens Einträge der Push-Läufe mit dem Code von `develop`, nicht „nichts“. Der Lauf von `backend-guards.yml`, den das Anlegen des Branches startet, kann einen setup-uv-Eintrag speichern, wenn der von `develop` verdrängt wurde; die alte Formulierung hätte einen korrekt vorbereiteten Branch als unbrauchbar erscheinen lassen (Nachtrag aus dem Review von #3291, #3273). |
| 1.11 | 2026-12-13 | §4.1: Ein Dispatch-Scan mit Pull-Request-Nummer läuft nicht mehr auf `develop` oder einem Tag: Job-`if:` plus sichtbarer Abbruch, Aufruf mit `--ref <branch>` statt `--ref develop` (Betreiberentscheidung 2026-12-13, #3289). Bis dahin konnte Code aus dem Pull Request über das Cache-Token des Jobs Einträge im Actions-Cache-Scope von `develop` hinterlegen, die Veröffentlichungs- und Testläufe wiederherstellen — abgeleitet aus der dokumentierten Plattformregel, nicht gemessen. Veröffentlichung (`docker-publish.yml`, `release-publish.yml`) ohne Actions-Cache; Guard-Regeln `untrusted-checkout-default-branch-cache` und `publishing-job-restores-actions-cache`. |
| 1.10 | 2026-12-13 | §4.1/§4.3: Ein per `workflow_dispatch` mit Pull-Request-Nummer gestarteter Scan lädt **kein SARIF** mehr nach Code Scanning hoch — `report-findings` läuft nur bei `push` —, meldet sich bei Docker Hub nicht an und lehnt eine Nummer ab, die nicht nur aus Ziffern besteht (Betreiberentscheidung 2026-12-13, #3282). Bis dahin ersetzte der Upload die Analyse der Start-Ref (`develop`) mit SARIF, das Code aus dem Pull Request geschrieben hatte. Restpfad über das weiterhin referenzierte `DOCKERHUB_TOKEN` dokumentiert und akzeptiert. Die Aussage aus v1.5, die leeren SARIF-Dateien „nur bei `push`“ schützten die Alerts der Start-Ref, ist zurückgenommen: Die Prüfung läuft in Skripten aus dem Pull Request. |
| 1.9 | 2026-12-12 | §4.1/§4.3: Der erste Lauf mit `-rate-limit 120` ist eingetragen (49033205002): 108 814 Anfragen, keine Fehler, 15:17 Minuten; die Liveness-Probe antwortete durchgehend in höchstens 0,40 Sekunden (#3284). |
| 1.8 | 2026-12-12 | §4.3: Der schnelle OpenAPI-Durchgang läuft mit `-rate-limit 120` statt 300. Die Aufzeichnung der Backend-Sicht (Lauf 49022853524) zeigt: Das Backend des Scan-Stacks ist die Grenze des Durchgangs (ein Prozess, ein Kern, rund 260 bis 277 bediente Anfragen pro Sekunde), die Rate von 300 wurde nie erreicht; ohne bindende Rate hält Nuclei früh im Durchgang mehr Anfragen offen, als das Backend in 10 Sekunden abarbeitet, und sie warten **vor** der Anwendung bis in das Timeout (3 394 bis 19 211 unbeantwortete Proben je Lauf). Ein fertiger Scan, bei dem mehr als 1 % der gezählten Anfragen Fehler waren, sagt das in einer Warnung. Die Aussage aus v1.7, die Zahl gleichzeitiger Anfragen erkläre die Timeouts nicht, ist zurückgenommen: Der lokale Stub war nie überlastet (#3284). |
| 1.7 | 2026-12-12 | §4.3: Der schnelle OpenAPI-Durchgang zeichnet die **Sicht des Backends** auf (Liveness-Latenz, laufende Anfragen, Latenz-Histogramm je Route alle 30 Sekunden; dazu das Backend-Log mit Zeitstempeln) und archiviert sie mit dem Artefakt. Anlass: Im ersten Lauf mit `-no-mhe` (49010431742) lief etwa jede sechste Probe in das 10-Sekunden-Timeout, auf allen Routen und Templates, in den letzten drei Minuten keine mehr; das Scanner-Log zeigt nicht, warum. Der Scan-Stack öffnet dafür den Metrik-Listener des Backends auf Loopback (#3284). |
| 1.6 | 2026-12-12 | §4.3: Die Untergrenze der OpenAPI-Durchgänge zählt **beantwortete** Anfragen (`requests` minus `errors` aus Nucleis Statistik, `--min-answered`) statt Nucleis Zähler `requests`, der auch gescheiterte und verworfene Anfragen enthält; beide Durchgänge laufen mit `-no-mhe`, damit Nuclei den eigenen Stack nicht zeitweise überspringt, und schreiben ein Fehlerprotokoll (`-error-log`) ins Artefakt (#3281). Anlass: Lauf 48985806950 war grün bei 109 002 gezählten Anfragen und 8 307 gezählten Fehlern, und der Meldung, der Host sei übersprungen worden. |
| 1.5 | 2026-12-12 | §4.1/§4.3: Der OpenAPI-Scan des Merge-Scans läuft in **zwei Durchgängen** nacheinander — alle Templates außer den zeitbasierten mit `-rate-limit 300`, die zeitbasierten (Antwortzeit als Orakel) allein mit `-rate-limit 25` und auf höchstens 25 gleichzeitige Anfragen eingestellt (Betreiberentscheidung 2026-12-12, #3269). Anlass: Die ersten beiden vollständigen Läufe endeten rot mit 100 bzw. 235 `time-based-sqli`-Treffern, die Latenz unter Last waren. Die Menge der zeitbasierten Templates wird je Lauf aus dem gepinnten Checkout abgeleitet (`scripts/security/list-nuclei-time-based-templates.py`). Drittes Ergebnispaar `openapi-time-results.*` mit eigener Code-Scanning-Kategorie; Job-Limit 40 → 55 Minuten; Untergrenze des schnellen Durchgangs 10 000 → 60 000 Anfragen; leere SARIF-Dateien nur bei `push`. Messwerte der ersten Läufe nachgetragen. |
| 1.4 | 2026-12-12 | §4.1/§4.3: Jeder Scan-Schritt des Merge-Scans trägt ein eigenes Zeitbudget im Schritt (`scripts/security/run-nuclei-bounded.sh`), der OpenAPI-Scan läuft mit `-rate-limit 300` statt 50, das Job-Limit steigt von 30 auf 40 Minuten und ist nur noch die letzte Grenze (#3269). Anlass: Seit dem 2026-08-07 endete kein einziger der 981 Push-Läufe erfolgreich (960 `cancelled`, 21 `failure`), weil der OpenAPI-Scan bei 50 Anfragen/s mindestens 40 Minuten braucht und der Job nur noch knapp 25 hatte. Die Angabe „16–19 Minuten, überwiegend Image-Build“ ist als historische Messung der Pull-Request-Lane gekennzeichnet. DoD um das Zeitbudget ergänzt. |
| 1.3 | 2026-10-12 | §4.2: Hinweis auf die angehobenen Rate-Limits im gemeinsamen Scan-Stack (#2248, NFR-015 §4.2). `RATE_LIMIT_DEVICE_PAIRING_REDEEM` bleibt bewusst auf Produktionswert, weil das Template `kamerplanter-device-pairing-bruteforce` dessen 429 auf diesem Stack prüft. |
| 1.2 | 2026-09-19 | §3.3 auf den Ist-Zustand gebracht (#1543): Der operative Pin ist der Commit-Digest `nuclei_templates_commit` in `.github/renovate-pins.yaml`, das Tag `nuclei_templates_version` ist nur noch sein Label; der Renovate-Custom-Manager fängt beide in einem Match. Die Tag-Auflösungs-Zusicherung entfällt in allen drei Scan-Lanes (unter einem Digest-Pin nur noch Fehlalarm) und wird auf der Pull-Request-Lane durch die Existenzprüfung des Digests ersetzt. Die frühere Beschreibung über eine Repository-Variable `vars.NUCLEI_TEMPLATES_SHA` entsprach der Implementierung nie. |
| 1.1 | 2026-04-28 | Spec-Followup nach PR-#115-Review: Pinning-Logik in §3.3 auf `git clone` + `git checkout SHA` korrigiert (vorher bestand das `.git`-Verzeichnis bei `-update-templates` nicht zuverlässig). Nightly-Cron in §4.2 von `0 1 * * *` auf `0 0 * * *` vorgezogen, damit das schnellere Tool zuerst gegen Staging läuft (ZAP folgt 60 Min später). Frontend-Storage-Check in `kamerplanter-jwt-leak.yaml` (§3.2) ergänzt. |
| 1.0 | 2026-04-28 | Erstversion — Template-basiertes Security-Scanning für Frontend, Backend und exponierte Infrastruktur. Pflicht-Template-Sets, CI-Gate, SARIF-Reporting, Triage-Workflow und Akzeptanzkriterien definiert. |

# NFR-014: Nuclei-Security-Scanning

## Abgrenzung zu bestehenden NFRs

| NFR | Fokus | Definiert |
|---|---|---|
| NFR-008 | Funktionale Teststrategie, Testpyramide | **Funktionale** Tests (Unit, Integration, E2E) |
| NFR-008a | E2E-Selenium-Konventionen | **Wie** Selenium-Tests aufgebaut sind |
| NFR-009 | Dependency-Lifecycle, CVE-Scanning auf Paket-Ebene (`npm audit`, `pip-audit`) | **Sicherheit der Dependencies** |
| **NFR-014 (dieses Dokument)** | Template-basiertes Schwachstellen-Scanning gegen die laufende Anwendung | **Sicherheit der eingesetzten Anwendung** |
| NFR-015 | OWASP-ZAP-Scanning (Spider + Active/Passive Scan) | **Tiefes** DAST-Scanning, Business-Logic-Schwachstellen |

NFR-014 und NFR-015 sind **komplementär**:

- **Nuclei** (NFR-014) ist breit, schnell und Template-getrieben. Es prüft auf bekannte CVEs, Default-Credentials, Misconfigurations, exponierte Pfade und Tech-Stack-Indikatoren. Laufzeit: Minuten.
- **OWASP ZAP** (NFR-015) ist tief, langsamer und verhaltensbasiert. Es spidert die Anwendung, fuzzed Parameter und sucht nach Klassen von Schwachstellen (Injection, XSS, Broken Auth). Laufzeit: bis zu mehrere Stunden.

NFR-009 schützt vor verwundbaren Bibliotheken **bevor** sie deployt werden. NFR-014 schützt vor Konfigurationsfehlern und unsicheren Endpunkten **nachdem** die Anwendung deployt ist.

---

## 1. Business Case

### 1.1 User Stories

**Als** Security Officer
**möchte ich** automatisierte Schwachstellen-Scans gegen jede deployte Version
**um** Misconfigurations, exponierte Endpunkte und bekannte CVEs vor produktiver Freigabe zu erkennen.

**Als** DevOps Engineer
**möchte ich** dass jeder Pull Request gegen eine Staging-Instanz mit Nuclei gescannt wird
**um** Regressionen in der Sicherheitskonfiguration sofort sichtbar zu machen.

**Als** Backend-Entwickler
**möchte ich** dass exponierte Debug-Endpunkte, Header mit Informationsleck und vergessene Standard-Logins automatisch erkannt werden
**um** keine kritische Konfiguration zu übersehen.

**Als** Frontend-Entwickler
**möchte ich** dass das ausgelieferte Bundle, statische Assets und Reverse-Proxy-Konfiguration auf Information-Disclosure geprüft werden
**um** keine `.env`-Dateien, Source-Maps oder Backup-Dateien produktiv erreichbar zu machen.

**Als** Auditor
**möchte ich** archivierte Scan-Reports mit Commit-Hash und Zeitstempel
**um** den Sicherheitszustand zu jedem deployten Stand nachweisen zu können.

### 1.2 Geschäftliche Motivation

**Sicherheit**:
- Kamerplanter verarbeitet personenbezogene Daten (REQ-023, REQ-024, REQ-025) und Sensor-/Erntedaten — ein Information Disclosure ist unmittelbar DSGVO-relevant.
- Über 60 % aller produktiv ausgenutzten Schwachstellen in Web-Anwendungen sind auf bekannte Misconfigurations oder ungeschützte Standardpfade zurückzuführen, nicht auf neuartige Zero-Days.
- Template-basiertes Scanning erkennt diese Klasse von Fehlern in Sekunden — manuelle Reviews skalieren nicht über alle Service-Updates hinweg.

**Geschwindigkeit & Skalierung**:
- Nuclei führt 10.000+ Templates parallel in unter 10 Minuten gegen eine Staging-Instanz aus.
- Im Vergleich zu OWASP ZAP Full-Scan (Stunden) ist Nuclei für den PR-Gate-Schritt deutlich besser geeignet.
- Die Template-Bibliothek wird kontinuierlich von der Community aktualisiert — neue CVEs sind innerhalb weniger Tage abdeckbar, ohne eigenen Scanner-Code zu schreiben.

**Reproduzierbarkeit**:
- YAML-Templates sind les- und versionierbar — Findings können exakt einer Template-ID zugeordnet werden.
- SARIF-Output integriert sich direkt mit GitHub Code Scanning, womit Findings im PR sichtbar werden.

### 1.3 Fachliche Beschreibung

Praktisches Beispiel:

> **Szenario**: Ein Entwickler fügt versehentlich `app.mount("/static", StaticFiles(directory=".", html=True))` in eine FastAPI-Konfiguration ein. Damit wird das Repository-Root inklusive `.env`, `pyproject.toml` und Backups produktiv ausgeliefert.
> **Ohne NFR-014**: Der Fehler bleibt unerkannt, bis er in einem manuellen Audit auffällt — oder ein Angreifer ihn ausnutzt.
> **Mit NFR-014**: Beim PR-Build deployt Skaffold die Anwendung in eine Ephemeral-Namespace, Nuclei läuft mit den Templates `exposures/files/*` und `misconfiguration/*` und meldet das exponierte `.env` als High-Severity-Finding. Der CI-Gate blockiert den Merge.

---

## 2. Scope & Geltungsbereich

### 2.1 Was MUSS gescannt werden

| Ziel | Erfasst durch | Frequenz |
|---|---|---|
| Backend-API (FastAPI) — `/api/v1/...` | Nuclei `http://backend:8000` | Pro PR + täglich |
| Frontend-Bundle & statische Assets — `/` | Nuclei `http://frontend:5173` | Pro PR + täglich |
| Reverse-Proxy / Ingress (Traefik) | Nuclei gegen Public-Hostname | **Offen** — der ephemere Nightly-Stack enthält keinen Ingress, siehe §4.2 |
| OpenAPI-Spezifikation — `/api/v1/openapi.json` | Nuclei `-input openapi.json` | Pro PR |
| Kamerplanter-Knowledge-Service (sofern deployt) | Nuclei gegen Service-URL | Pro PR + täglich |

### 2.2 Was MUSS gefunden werden

**MUSS** erkannt werden — diese Template-Kategorien sind verpflichtend aktiviert:

| Kategorie | Templates | Beispiele für relevante Findings |
|---|---|---|
| `exposures/files` | ~250 Templates | `.env`, `.git/config`, `pyproject.toml`, Backups (`*.bak`, `*~`), Source-Maps |
| `exposures/configs` | ~80 Templates | `nginx.conf`, `application.yml`, `docker-compose.yml`, `kubeconfig` |
| `exposures/tokens` | ~60 Templates | AWS Keys, GitHub Tokens, JWT in Body, Slack-Webhooks |
| `misconfiguration` | ~700 Templates | Debug-Mode aktiv, fehlende Security-Headers, öffentliche Admin-Panels |
| `default-logins` | ~150 Templates | Default-Credentials in Tools, Admin-Panels, Dashboards |
| `cves` | ~5.000 Templates (gefiltert nach Tech-Stack) | Bekannte CVEs in eingesetzten Frameworks |
| `vulnerabilities/generic` | ~200 Templates | Open Redirect, Path Traversal, SSRF (passiv erkannt) |
| `technologies` | ~400 Templates | Tech-Stack-Detection (für nachgelagerte CVE-Filterung) |
| `http/headers` (custom) | Eigene Templates | Pflicht-Security-Headers (CSP, HSTS, X-Content-Type-Options) |

### 2.3 Was wird ausdrücklich NICHT durch NFR-014 abgedeckt

- **Tiefes Fuzzing** und Active-Scan von Parametern → siehe NFR-015 (ZAP Full-Scan).
- **Authentifizierte Business-Logic-Tests** (z. B. Tenant-Isolation, AuthZ-Matrix) → siehe NFR-015 + dedizierte Selenium-Tests aus NFR-008a. Der OpenAPI-Scan aus §4.3 läuft zwar mit dem Token **eines** Fixture-Nutzers (Rolle `grower` ohne Admin-Scope im Fixture-Tenant), damit seine Payloads die Handler erreichen statt des 401-Gates; Rollen, mehrere Tenants und deren Grenzen prüft er nicht.
- **CVE-Scanning der Dependencies vor Deployment** → siehe NFR-009.
- **SAST / Source-Code-Analyse** → außerhalb des Scopes dieses NFR (eigenes Backlog).

---

## 3. Template-Strategie

### 3.1 Pflicht-Template-Sets

**MUSS**: Folgende Tag-Kombinationen werden in CI ausgeführt:

```bash
# PR-Gate (schneller Lauf, < 5 min)
nuclei \
  -tags "exposure,misconfig,default-login,token-spray" \
  -severity "medium,high,critical" \
  -target "$STAGING_URL" \
  -j -o results.jsonl \
  -sarif-export results.sarif \
  -rl 50 \
  -timeout 10

# Daily-Scan (vollständig, < 30 min)
nuclei \
  -tags "exposure,misconfig,default-login,cve,vulnerability,intrusive" \
  -severity "low,medium,high,critical" \
  -target "$STAGING_URL" \
  -j -o results.jsonl \
  -sarif-export results.sarif \
  -rl 100 \
  -timeout 15
```

**MUSS**: Das öffentliche `nuclei-templates`-Repository (`projectdiscovery/nuclei-templates`) wird vor jedem Lauf via `-update-templates` aktualisiert.

**SOLL**: Templates der Kategorie `intrusive` und `dos` werden ausschließlich gegen dedizierte Test-Umgebungen ausgeführt — niemals gegen Staging mit produktiven Daten.

### 3.2 Eigene Templates

**MUSS**: Projekt-eigene Templates liegen unter `tests/security/nuclei-templates/` und werden mitversioniert.

| Template | Zweck | Severity |
|---|---|---|
| `kamerplanter-security-headers.yaml` | Prüft `Strict-Transport-Security`, `Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` | High |
| `kamerplanter-cors-misconfig.yaml` | Prüft, dass `Access-Control-Allow-Origin: *` nicht in Kombination mit `Allow-Credentials` ausgeliefert wird | High |
| `kamerplanter-debug-endpoints.yaml` | Prüft, dass `/docs`, `/redoc`, `/openapi.json` in produktiver Umgebung gemäß Konfiguration entweder gesperrt oder authentifiziert sind | Medium |
| `kamerplanter-tenant-leak.yaml` | Prüft, dass `tenant_key` / `tenant_slug` nicht in Fehlerantworten unauthentifizierter Requests erscheint | High |
| `kamerplanter-jwt-leak.yaml` | Prüft, dass JWTs nicht in URL-Pfaden, Logs (`/health`-Response), HTML-Antworten oder im Frontend-Bundle in `localStorage`/`sessionStorage`/Service-Worker-Caches geschrieben werden (Headless-Mode mit `headless: true`) | Critical |
| `kamerplanter-source-map.yaml` | Prüft, dass `*.map`-Dateien nicht in produktiven Frontend-Builds ausgeliefert werden | Medium |

Beispiel — `kamerplanter-security-headers.yaml`:

```yaml
id: kamerplanter-security-headers

info:
  name: Kamerplanter — Pflicht-Security-Headers
  author: kamerplanter-security
  severity: high
  description: |
    Verifiziert, dass alle in NFR-014 §3.2 geforderten Security-Headers
    bei jeder HTTP-Antwort des Reverse-Proxy gesetzt sind.
  reference:
    - spec/nfr/NFR-014_Nuclei-Security-Scanning.md
  tags: kamerplanter,headers,misconfig

http:
  - method: GET
    path:
      - "{{BaseURL}}/"
    matchers-condition: and
    matchers:
      - type: word
        part: header
        words:
          - "strict-transport-security:"
          - "content-security-policy:"
          - "x-content-type-options: nosniff"
          - "referrer-policy:"
        condition: and
        case-insensitive: true
      - type: status
        status:
          - 200
          - 301
          - 302
```

### 3.3 Template-Versionierung & Reproduzierbarkeit

**MUSS**: Der Lauf in CI pinnt die Template-Sammlung auf einen konkreten Commit-SHA — nicht auf `latest` und nicht auf ein Tag. Der Pfad MUSS ein Git-Klon sein, da `nuclei -update-templates` einen Tarball-Sync durchführt und kein `.git`-Verzeichnis erzeugt:

```yaml
- name: Read the pinned community-template commit
  id: pin
  run: |
    commit=$(yq e '.nuclei_templates_commit' .github/renovate-pins.yaml)
    echo "commit=$commit" >> "$GITHUB_OUTPUT"

- name: Clone & checkout pinned community templates
  env:
    COMMIT: ${{ steps.pin.outputs.commit }}
  run: |
    git clone --filter=blob:none --no-checkout \
      https://github.com/projectdiscovery/nuclei-templates.git \
      ./nuclei-templates
    git -C ./nuclei-templates fetch --depth=1 origin "$COMMIT"
    git -C ./nuclei-templates checkout FETCH_HEAD

- name: Run Nuclei against pinned templates
  run: |
    nuclei -t ./nuclei-templates -tags "${TAGS}" -severity "${SEVERITY}" ...
```

**MUSS**: Der SHA steht als `nuclei_templates_commit` in `.github/renovate-pins.yaml` und wird von einem Renovate-Custom-Manager aktualisiert (vgl. NFR-009), damit der Update-PR nur diese Datei berührt. Der Manager fängt den Digest **und** das unmittelbar darunter stehende Tag-Label `nuclei_templates_version` in *einem* Match, sodass Renovate beide Zeilen in demselben Pull Request bewegt.

**MUSS**: Das Tag ist ausschließlich Beschriftung — es dient dem Log und dem menschlichen Leser. Keine Lane löst zur Scan-Zeit ein Tag auf.

> **Warum kein Tag-Pin mit Zusicherung (#1543).** Bis zum 2026-09-19 pinnte die
> Implementierung das Tag und sicherte im Scan zu, dass es noch auf einen von
> Hand eingetragenen Commit zeigt. Renovate konnte nur die Tag-Hälfte bewegen —
> der Commit stand über dreißig Zeilen Prosa unterhalb des Datasource-Kommentars
> und war damit konstruktionsbedingt unverwaltet. Jede Anhebung lieferte also ein
> Paar, dessen Hälften auseinanderlagen: #1280 (gemergt; der Nightly-Scan startete
> daraufhin zwei Nächte lang nicht, repariert erst durch #1312) und #1454 (vor dem
> Merge gefangen). Unter einem Digest-Pin ist das Risiko, das die Zusicherung
> abdeckte — ein verschobenes Upstream-Tag — strukturell abwesend und nicht bloß
> unzugesichert: Der Scan liest kein Tag. Die Zusicherung entfällt deshalb in
> allen drei Lanes; sie könnte dort nur noch Fehlalarm erzeugen.

**MUSS**: Ein Pull Request, der `.github/renovate-pins.yaml` ändert, prüft vor dem Merge, ob der gepinnte Digest upstream überhaupt existiert (`security-nuclei-templates.yml`, ein API-Roundtrip auf `…/git/commits/<sha>`, kein Arbeitsbaum). Ein Tippfehler im Pin bricht sonst jede Scan-Lane erst nach dem Merge — die Form, die #1312 bereits einmal gekostet hat.

> **Was diese Prüfung NICHT leistet.** GitHub teilt eine Objektdatenbank über das
> Fork-Netzwerk, also antwortet `…/git/commits/<sha>` auch für ein Commit, das nur
> in einem Fork existiert und nie ein Upstream-Tag trug — dieselbe Eigenschaft,
> die `git fetch origin "$COMMIT"` in den Scan-Lanes überhaupt funktionieren
> lässt. Die zurückgezogene `ls-remote`-Zusicherung band den Pin an ein
> Upstream-Tag; diese Prüfung bindet ihn an die Holbarkeit eines Objekts. Das ist
> ein bewusster Tausch und keine strikt bessere Frage: sie beantwortet, was die
> Lanes brauchen (ist das holbar?), und lässt fallen, was sie nicht mehr
> konsumieren (zeigt ein Tag dorthin?). Ein falscher, aber holbarer Digest wird im
> Review des Renovate-PRs gefangen — dort entsteht der Wert.

**SOLL**: Alle eigenen Templates werden vor dem Merge mit `nuclei -validate -t tests/security/nuclei-templates/` syntaktisch geprüft (Pre-Commit-Hook + CI-Schritt).

---

## 4. CI/CD-Integration

### 4.1 Merge-Scan (schneller Scan)

**MUSS**: Jeder Commit, der auf `develop` landet und die deployte Fläche berührt,
löst einen Nuclei-Scan mit dem schnellen Profil aus
(`.github/workflows/security-nuclei-postmerge.yml`, Trigger `push`).

**KANN**: Ein Pull Request wird vor dem Merge gescannt, indem der Workflow per
`workflow_dispatch` mit der Pull-Request-Nummer gestartet wird — der
Checkout-Schritt löst daraus `refs/pull/<n>/merge` auf:

```bash
gh workflow run security-nuclei-postmerge.yml --ref <branch> -f pull_request=<nummer>
```

Das ist der vorgesehene Weg für Änderungen an genau der Oberfläche, die die
eigenen Templates aus §3.2 beobachten: Security-Header, CORS, Fehlerkörper,
Debug-Endpunkte, Frontend-Bundle.

**MUSS** (Betreiberentscheidung 2026-12-13, #3282): Ein so gestarteter Scan
führt Code aus dem Pull Request aus — dessen Composite Action, Skripte und
Compose-Dateien. Deshalb gilt für ihn:

- **Kein SARIF-Upload.** Der Job `report-findings` läuft nur bei `push`
  (`if: always() && github.event_name == 'push'` auf Job-Ebene). Ein Upload
  ersetzt die Code-Scanning-Analyse der Ref, von der der Lauf gestartet wurde
  — beim bis #3289 dokumentierten Aufruf mit `--ref develop` also
  `refs/heads/develop` —, und die SARIF-Dateien hat
  Code aus dem Pull Request geschrieben. Bis #3282 lief der Upload auch beim
  Dispatch; ein Pull Request konnte so die Alerts von `develop` schließen oder
  erfinden. Sein Urteil zeigt ein Dispatch-Scan jetzt nur noch über Rot/Grün
  des Laufs (Schritt „Fail on High/Critical findings") und das Artefakt
  `nuclei-scan-results-pr<n>-<sha>`.
- **Kein Docker-Hub-Login.** Der Login-Schritt läuft nur, wenn keine
  Pull-Request-Nummer übergeben wurde (`if: github.event.inputs.pull_request
  == ''`; bei `push` ist der Input `null` und gilt als leer). Der Scan zieht
  seine Images dann anonym — möglicherweise ins anonyme Pull-Limit von Docker
  Hub laufend; nicht gemessen.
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

> **Kein Actions-Cache beim Veröffentlichen (Betreiberentscheidung 2026-12-13,
> #3289).** Unabhängig vom Dispatch-Pfad kann jeder Code, der in einem Lauf auf
> `develop` läuft, Einträge im Cache-Scope von `develop` hinterlegen. Die acht
> Image-Builds in `docker-publish.yml` und die eigenen Jobs des Release-Laufs in
> `release-publish.yml` (nicht der wiederverwendbare Veröffentlichungs-Workflow,
> den der Guard nicht liest) nutzen deshalb keinen Actions-Cache mehr (`type=gha`
> entfernt, `setup-uv` mit `enable-cache: false` — der Standard `auto` cacht auf
> GitHub-gehosteten Runnern auch bei `workflow_dispatch`). Kosten: kalte Builds,
> Dauer nicht gemessen. Die Regel `publishing-job-restores-actions-cache` in
> `scripts/check_untrusted_checkout_permissions.py` lehnt einen Cache in jedem
> Job ab, der etwas veröffentlichen darf (Schreibrecht auf `contents`,
> `packages`, `attestations`, `id-token`, `deployments` oder `pages`) oder ein
> Urteil melden darf (Schreibrecht auf `checks`, `statuses`, `security-events`
> oder `actions`, #3290 — der Bericht von `e2e-nightly.yml` läuft dafür in einem
> eigenen `report`-Job ohne Cache; dessen Inhalt bleibt das JUnit-XML des
> Jobs mit Cache, denn die Regel verfolgt keine Artefakte). `issues`,
> `pull-requests` und `discussions` zählen nicht. Nicht erreichbar für die
> Prüfung: wiederverwendbare Workflows (`uses:` auf Job-Ebene) — darunter der
> Trivy-Job in `build-static-tests.yaml`, dessen Action die Trivy-DB per
> Default aus dem Actions-Cache wiederherstellt.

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
> `scripts/check_untrusted_checkout_permissions.py` erzwingt das Überspringen
> und, dass kein Upload in einem Lauf mit Pull-Request-Checkout laufen kann.

> **Warum kein Label-Trigger mehr (2026-09-20, Issue #1607).** Bis dahin stand
> hier „Label `security-scan`". Das Label existierte in diesem Repository
> **nicht** — die dokumentierte Aufrufform rief nichts auf, die Lane war nie
> vor einem Merge gelaufen. Und weil GitHub `pull_request: types: [labeled]`
> nicht nach Label-*Namen* filtern kann, lag die Auswahl im `if:` des Jobs,
> also *nach* dem Einreihen des Laufs: jedes beliebige Label an jedem
> beliebigen Pull Request reihte hier einen Lauf ein, der sofort übersprang.
> Gemessen über 2026-09-13T05:54Z .. 2026-09-20T16:39Z: **300 `pull_request`-Läufe,
> 277 übersprungen + 23 abgebrochen, 0 ausgeführt.** Das Label
> `security-scan` existiert seit #1607 und ist in `.github/settings.yml`
> deklariert, ist aber ein reiner **Triage-Marker** und löst nichts aus.

> **Warum kein Scan bei jedem Push auf jedem Pull Request.** Bis zum 2026-08-07
> forderte dieser Abschnitt genau das, und der Workflow tat es auch — er kam nur
> nie zu einem Ergebnis. Über die 100 jüngsten Läufe gemessen (Fenster ab
> 2026-08-05T21:15): **85 abgebrochen, 7 erfolgreich, 6 fehlgeschlagen, 2
> laufend**; von den 20 jüngsten Läufen wurde **jeder** abgebrochen. Ein
> vollständiger Scan dauert gemessen 16–19 Minuten. Zwei Ursachen takten kürzer:
> jeder weitere Push auf den Branch verdrängte den laufenden Scan über
> `cancel-in-progress: true` — Folge-Commit, Renovate-Update oder der Rebase, den
> `strict: true` nach jedem fremden Merge erzwingt —, und der Pull Request selbst
> wurde über das `automerge`-Label gemergt, sobald die beiden *required* Checks
> meldeten, also lange bevor der Scan fertig war.
>
> Weder `cancel-in-progress: false` noch ein engerer `paths:`-Filter behebt das.
> Der Filter — seit dem 2026-08-01 unverändert und damit im gesamten Messfenster
> aktiv — bestimmt, wie **oft** die Lane startet, nicht, ob ein gestarteter Lauf
> sein Urteil erreicht; und ein Lauf, der nie verdrängt wird, scannt jeden
> Zwischenstand einer Commit-Serie zu je 16–19 Minuten und verliert am Ende
> trotzdem gegen den Merge seines eigenen Pull Requests. Falsch war die
> **Platzierung** eines 16-bis-19-Minuten-Jobs an einem Per-Push-Trigger in einem
> Repository, das unter `strict: true` per `automerge` mergt. Dass die Dauer die
> Variable ist und nicht das Concurrency-Flag, ist im Repository gemessen:
> `.github/settings.yml` hält für `e2e-smoke` (~11 min, identische
> Concurrency-Form) im selben Merge-Train „7 completed, 3 cancelled" fest — 70 %
> gegen die 15 % dieser Lane.
>
> Der Scan läuft deshalb einmal pro gemergtem Commit. Das ist eine bewusste
> Verringerung der Abdeckung im Sinne von NFR-018 §4 und ausdrücklich keine
> Reparatur: Ein High/Critical-Befund erscheint jetzt **nach** dem Merge statt
> daneben. Verloren geht dabei nichts, was tatsächlich geliefert wurde — der
> Check war nie *required* (`.github/settings.yml`), ein abgebrochener Lauf
> blockierte nichts und meldete nichts. Was bleibt, ist ein Fenster von einem
> Merge Breite; §4.2 fängt es spätestens nachts auf, allerdings **ohne** die
> OpenAPI-Fläche aus §4.3, die die Nightly nicht abdeckt.

Der folgende Entwurf zeigt nur die Form des Scans. Er hält **nicht** fest,
wie der Workflow die Rechte trennt: Dort hat der Scan-Job nur `contents:
read`, der SARIF-Upload liegt im Job `report-findings` (#1614) und läuft nur
bei `push` (#3282, siehe oben).

```yaml
# .github/workflows/security-nuclei-postmerge.yml
name: Security — Nuclei Post-Merge Scan

on:
  push:
    branches: [develop]
  # on demand, pre-merge: the dispatch IS the selection (#1607)
  workflow_dispatch:
    inputs:
      pull_request:
        required: false
        type: string

jobs:
  nuclei-scan:
    name: Nuclei Scan (fast profile)
    runs-on: ubuntu-latest
    timeout-minutes: 69
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@v4

      - name: Spin up ephemeral stack
        run: |
          docker compose -f docker-compose.ci.yml up -d
          ./scripts/wait-for-stack.sh http://localhost:8000/health 60

      - name: Run Nuclei (PR profile)
        uses: projectdiscovery/nuclei-action@v3
        with:
          target: "http://localhost:8000,http://localhost:5173"
          templates: "tests/security/nuclei-templates"
          tags: "exposure,misconfig,default-login,token-spray,kamerplanter"
          severity: "medium,high,critical"
          rate-limit: 50
          output: results.jsonl
          sarif-export: results.sarif

      - name: Upload SARIF to GitHub Code Scanning
        if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: results.sarif
          category: nuclei-pr

      - name: Archive raw results
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: nuclei-pr-results-${{ github.sha }}
          path: |
            results.jsonl
            results.sarif
          retention-days: 90

      - name: Fail on High/Critical findings
        run: |
          jq -r '.info.severity' results.jsonl \
            | grep -E '^(high|critical)$' \
            && { echo "::error::High/Critical Nuclei findings detected"; exit 1; } \
            || echo "No High/Critical findings."
```

**MUSS**: Jeder Scan-Schritt des Merge-Scans trägt ein **eigenes Zeitbudget im
Schritt** und läuft dazu unter `scripts/security/run-nuclei-bounded.sh
--budget-seconds <n>`. Läuft ein Scan über sein Budget, scheitert der **Schritt**
mit einem Satz, der sagt, wie weit der Scan gekommen ist; die nachfolgenden
`if: always()`-Schritte (Abdeckungs-Urteil, Artefakt-Upload, Teardown) laufen
weiter, und der Lauf endet `failure` — nicht `cancelled`.

| Schritt | Budget | Gemessen |
|---|---|---|
| Stack-Start, Pins, Templates, Installation | — | 2:59–3:39 min (vier Läufe, 2026-12-05 … 2026-12-11) |
| HTTP-Fläche (§3.1, `-rate-limit 50`) | 480 s | 2:50–3:00 min (dieselben vier Läufe) |
| OpenAPI-Fläche, schneller Durchgang (§4.3, `-rate-limit 75`) | 1800 s | bei `-rate-limit 300`: 7:50 und 8:31 min (Läufe 48965314175, 48970578162; damals noch mit allen 45 Templates), 10:26 und 6:58 min (49010431742, 49022853524). Bei 120: 15:17 min (Lauf 49033205002, 108 814 Anfragen, keine Fehler) — alle unauthentifiziert. Authentifiziert (#3273), noch bei 120: 942 s, 108 971 Anfragen, 5 719 Fehler (5,2 %; Lauf 49154676008) und Budget von 1200 s überschritten bei 107 404 Anfragen und 12 899 Fehlern (49158461390). Bei 75 sind für rund 109 000 Anfragen etwa 24 Minuten (1 453 s) zu erwarten; der Verifikationslauf steht aus. |
| OpenAPI-Fläche, zeitbasierter Durchgang (§4.3, `-rate-limit 25`) | 600 s | 323 s (Lauf 48985806950, 8 026 Anfragen, keine Fehler); gegen einen Stub ebenfalls 323 s — unauthentifiziert. Authentifiziert (#3273): 323 s, 8 022 Anfragen, keine Fehler (49154676008); 329 s, 8 017 Anfragen, keine Fehler (49158461390). |
| Urteil, Upload, Teardown | — | unter 1 min |

**MUSS**: Das `timeout-minutes` des Jobs ist die **letzte** Grenze, nicht die
erste: Es liegt mindestens zehn Minuten über der Summe der Scan-Budgets. Der
Wert ist **69**: 48 Minuten Budgets, mindestens 58 gefordert; die Schritt-Limits hinter den Budgets summieren sich auf 55 Minuten (10 + 32 + 13), mit der Template-Aufteilung und ihrer Installation auf 60 (+ 3 + 2) und mit Fixture-Seeding und Token-Schwärzung auf 64 (+ 3 + 1, #3273 — das Seeding hat ein Limit, weil das Token, das es ausstellt, die Schritte danach überdauern muss, §4.3), sodass auch dann fünf Minuten für Start (gemessen rund 3,5), Urteil, Upload und Teardown bleiben, wenn jeder dieser Schritte bis an sein Limit läuft. Ein `timeout-minutes` an einem
Scan-Schritt liegt mindestens eine Minute **hinter** dessen Budget. Beides hält
`src/backend/tests/unit/guards/test_nuclei_scans_are_bounded.py`, ebenso, dass
kein Nuclei-Scan in einem Workflow ohne Budget läuft (begründete Ausnahme: die
Nightly aus §4.2, gemessen rund 8,5 Minuten unter einem 60-Minuten-Limit).

> **Warum ein Job-Limit allein kein Urteil ist (2026-12-12, Issue #3269).** Bis
> dahin war das Job-Limit von 30 Minuten die einzige Uhr des Merge-Scans. Über
> die gesamte Zeit seit der Umstellung auf den Merge-Trigger gemessen
> (2026-08-07 … 2026-12-11): **981 Push-Läufe, 960 `cancelled`, 21 `failure`,
> 0 erfolgreich.** In jedem Lauf, dessen Schrittzeiten noch abrufbar waren, war
> alles bis einschließlich des HTTP-Scans nach rund sechseinhalb Minuten fertig;
> danach lief der OpenAPI-Scan bis zum Job-Limit, und **kein** Schritt dahinter
> wurde ausgeführt — auch die `if: always()`-Schritte nicht. Die HTTP-Ergebnisse,
> die nach gut sechs Minuten vorlagen, gingen mit dem Job verloren, und `cancelled`
> liest sich wie „von einem neueren Lauf verdrängt“. Die früher hier genannten
> „16–19 Minuten, überwiegend Image-Build“ waren eine Messung der
> Pull-Request-Lane vor dem 2026-08-07 und beschreiben den Merge-Scan nicht: Der
> Stack-Start dauert heute rund drei Minuten.

### 4.2 Nightly Full-Scan

**MUSS**: Täglich um 02:00 Europe/Berlin läuft ein vollständiger Nuclei-Scan gegen einen **ephemeren Stack, den der Workflow selbst startet** — dieselbe Konstruktion wie in den E2E-Suiten (`docker-compose.e2e.yml` + `docker-compose.security.override.yml`).

> **Warum nicht Staging.** Die ursprüngliche Fassung dieses Abschnitts verlangte einen Scan gegen eine Staging-Umgebung und las das Ziel aus `vars.STAGING_BASE_URL`. Diese Variable wurde nie konfiguriert und es existiert keine Staging-Umgebung, gegen die sie zeigen könnte. Folge: von der Einführung des Workflows bis zum 2026-08-01 scheiterte **jeder** geplante Lauf am ersten Step, und es wurde nie ein einziger Scan ausgeführt. Der Meldeweg für Findings — der Issue-Step — meldet in genau diesem Fehlermodus Erfolg, weil er ohne `results.jsonl` nur eine Notice absetzt. Eine Anforderung, deren Erfüllung von einer Umgebung abhängt, die es nicht gibt, ist keine Abdeckung, sondern deren Anschein.
>
> Der ephemere Stack wird aus dem gescannten Commit gebaut und danach abgeräumt. Er ist damit reproduzierbar und an den Commit gebunden, hat aber eine bewusste Grenze: er prüft **nicht** die Reverse-Proxy-/Ingress-Schicht aus der Tabelle in §2.4, weil die im Compose-Stack nicht existiert. Diese Zeile bleibt offen, bis eine deployte Umgebung existiert.

> **Rate-Limits im Stack (#2248).** `docker-compose.security.override.yml` hebt die Budgets der anonym erreichbaren Routen an (Login, Registrierung, Passwort-Reset, Refresh, E-Mail-Wechsel-Bestätigung/-Rücknahme, Kalender-Feed, `/api/health`), damit ZAPs differenzielle Regeln keinen 401/429-Wechsel als Befund lesen (NFR-015 §4.2). Nuclei sieht auf diesen Routen deshalb kein 429. `RATE_LIMIT_DEVICE_PAIRING_REDEEM` bleibt ausdrücklich auf dem Produktionswert: das Template `kamerplanter-device-pairing-bruteforce` prüft genau dieses 429. Ein neues Template, das ein anderes Rate-Limit auf diesem Stack prüfen soll, muss dessen Eintrag in `src/backend/tests/unit/guards/test_scan_stack_rate_limits.py` nach `_LEFT_AT_PRODUCTION` verschieben.

**KANN**: Der `workflow_dispatch`-Input `target` überschreibt das Ziel mit einer externen URL. Er ist bewusst **nicht** an eine Repository-Variable gebunden: eine Variable, die im Hintergrund umlenkt, was gescannt wird, ist derselbe Fehlermodus wie der oben beschriebene.

**MUSS**: `KP_REQUIRE_DEBUG_LOCKDOWN` wird **nur** für ein externes, produktionsäquivalentes Ziel auf `1` gesetzt. Gegen den ephemeren Stack bleibt es leer — dort sind `/docs`, `/redoc` und `/openapi.json` absichtlich offen (`KAMERPLANTER_MODE: full`), und ein dauerhaft wiederkehrendes Medium-Finding gegen ein korrekt gebautes Ziel ist der Weg, auf dem ein SARIF-Feed aufhört, gelesen zu werden.

Skizze (der reale Workflow steht in `.github/workflows/security-nuclei-nightly.yml`):

```yaml
# .github/workflows/security-nuclei-nightly.yml
on:
  schedule:
    - cron: "0 0 * * *"  # 01:00 Europe/Berlin (winter) / 02:00 (sommer) — Nuclei zuerst, ZAP folgt 60 Min später (NFR-015 §4.3)
  workflow_dispatch:

jobs:
  nuclei-full-scan:
    timeout-minutes: 60
    permissions:
      contents: read
      security-events: write
      issues: write
    steps:
      - uses: actions/checkout@v4

      - name: Bring up ephemeral stack
        uses: ./.github/actions/ephemeral-stack

      - name: Run Nuclei (full profile)
        uses: projectdiscovery/nuclei-action@v3
        with:
          target: "http://127.0.0.1:8000 http://127.0.0.1:5173"
          templates: "tests/security/nuclei-templates"
          tags: "exposure,misconfig,default-login,cve,vulnerability,kamerplanter"
          severity: "low,medium,high,critical"
          rate-limit: 100
          output: results.jsonl
          sarif-export: results.sarif

      - name: Upload SARIF
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: results.sarif
          category: nuclei-nightly

      - name: Open issue for new High/Critical findings
        if: failure()
        uses: actions/github-script@v7
        with:
          script: |
            // siehe Abschnitt 6.2 — Triage-Workflow
```

**SOLL**: Ergebnisse werden in einem Markdown-Report konsolidiert und im Slack-/Mattermost-Channel `#security-alerts` veröffentlicht.

### 4.3 OpenAPI-Scan

**MUSS**: Vor jedem Merge wird die OpenAPI-Spezifikation mit `-input` gegen Nuclei gescannt — damit deklarierte Routen (auch undokumentierte) abgedeckt sind:

```bash
curl -s http://localhost:8000/api/v1/openapi.json -o openapi.json

nuclei \
  -input openapi.json \
  -input-mode openapi \
  -tags "exposure,misconfig,vulnerability" \
  -severity "high,critical" \
  -j -o openapi-results.jsonl
```

**MUSS**: Der schnelle Durchgang des OpenAPI-Scans im Merge-Scan (die beiden
Durchgänge stehen weiter unten) läuft mit `-rate-limit 75`, einem Zeitbudget
von 1800 Sekunden und einer Untergrenze von 60 000 **beantworteten** Anfragen
(`--min-answered`); ein Scan, der mit weniger „fertig“ wird, hat die Fläche
nicht geprüft und gilt als gescheitert. Die Untergrenze ist rund die Hälfte
dessen, was die beiden vollständig gemessenen Läufe mindestens beantwortet
bekamen (115 625 mit allen 45 Templates, 100 695 ohne die zeitbasierten) —
zwei Läufe sind eine dünne Grundlage, deshalb die Hälfte und nicht neun Zehntel.
Authentifiziert bekam der Durchgang mindestens 103 252 (49154676008) und, im
Lauf mit überschrittenem Budget, 94 505 (49158461390) beantwortet. Die
Untergrenze bleibt bei 60 000, bis ein Lauf mit Rate 75 gemessen ist.

**MUSS**: Die Untergrenze der OpenAPI-Durchgänge wird gegen **beantwortete**
Anfragen gehalten, nicht gegen Nucleis Zähler `requests`. Dieser Zähler ist
nicht „gesendet“: Nuclei zählt eine gescheiterte Anfrage mit und ebenso die
Payloads, die es verwirft, solange es einen Host als nicht erreichbar führt;
beide stehen zusätzlich in `errors`. Der Runner rechnet deshalb
`requests − errors` und nennt das Ergebnis im Urteil „mindestens N
beantwortet“. Das ist eine untere Schranke: In fünf Messungen gegen einen
Stub, der seine Antworten selbst zählt, lag dessen Zahl jedes Mal 1 bis 8
über `requests − errors`, nie darunter.

**MUSS**: Der OpenAPI-Scan liest seine Fixtures und läuft **authentifiziert**
(Betreiberentscheidung 2026-12-13, #3273). Gemessen an Nuclei v3.11.1:

- `scripts/security/seed-nuclei-openapi-fixtures.py` legt einen Eigentümer an,
  der die Organisation `nuclei-fixture` gründet und darin Standort, Fläche und
  Durchlauf anlegt. Der scannende Fixture-Nutzer tritt ihr über einen
  Einmal-Einladungslink als **`grower` ohne Admin-Scope** bei
  (Betreiberentscheidung 2026-12-13 „Grower statt Lead“, siehe unten). Das
  Skript liest die Mitgliedschaft danach zurück und bricht ab, wenn sie etwas
  anderes ist. Dann schreibt es
  `required_openapi_params.yaml` in Nucleis Form: eine Liste `var:` aus
  `name=value`-Zeichenketten. Nuclei liest die Datei aus seinem
  Arbeitsverzeichnis (`pkg/input/formats/formats.go`, `OpenAPIParamsCfgFile`)
  und übergeht jeden anderen Schlüssel ohne Meldung — die flache Map, die das
  Skript bis #3273 schrieb, las es als nichts, und jeder Durchgang prüfte den
  Platzhalter `/api/v1/t/string/…`. `test_seed_nuclei_openapi_fixtures.py` liest
  die Datei so, wie Nuclei sie liest, und wird rot, sobald der Nuclei-Pin
  wandert, bis die Form an der neuen Version nachgelesen ist.
- Das Token des Fixture-Nutzers geht mit **`-H <datei>`** auf jede Anfrage,
  auch auf die variierten. Aus dem `BearerAuth`-Schema des Dokuments erzeugt
  Nuclei v3.11.1 keinen Header (der abgeleitete Parameter hat kein Schema und
  wird übersprungen, `pkg/input/formats/openapi/generator.go`), und
  `-var Authorization=…` setzt ebenfalls keinen — beides gemessen. Die Datei
  liegt unter `$RUNNER_TEMP`, außerhalb des Arbeitsbereichs, den der
  Artefakt-Upload liest, mit Modus 0600; das Token wird im Log maskiert. Fehlt
  die Datei, startet der Durchgang nicht: Nuclei hielte den Pfad sonst für
  einen Header-Wert und scannte anonym. Nuclei schreibt die Rohanfrage jedes
  Treffers samt `Authorization`-Zeile in seine JSONL-Datei; ein eigener Schritt
  ersetzt das Token in allen Ausgaben der OpenAPI-Durchgänge (Ergebnisse,
  SARIF, Fehlerprotokolle, Logs), bevor etwas archiviert oder hochgeladen wird.
  Wert hätte es ohnehin nicht: Es ist mit dem eingecheckten Test-Secret des
  Stacks signiert und endet mit ihm.
- Zugriffstoken leben im Scan-Stack **60 Minuten**
  (`ACCESS_TOKEN_EXPIRE_MINUTES` in `docker-compose.security.override.yml`);
  die 15 Minuten der Produktion sind kürzer als der schnelle Durchgang allein.
  Die Summe der Schritt-Limits vom Seeding bis zum letzten OpenAPI-Durchgang
  liegt darunter (heute 53 Minuten).
- **Positivkontrolle je Durchgang:** Vor dem Durchgang wird der Request-Zähler
  des Backends (`http_requests_total` je Methode, Routenmuster und Status,
  NFR-007) gesichert, danach prüft `scripts/security/assert-nuclei-openapi-reach.py`
  zweierlei: Die 2xx-Antworten auf Routen unter `/api/v1/t/{tenant_slug}/`
  erreichen die Untergrenze, und das Token antwortet danach auf
  `/api/v1/t/<fixture-tenant>/sites` noch mit 200. Eine 2xx-Antwort dort setzt
  ein gültiges Token **und** einen Tenant voraus, dem der Nutzer angehört — ein
  Durchgang ohne Token oder auf dem Platzhalter zählt null. Dafür muss der
  Platzhalter-Tenant `string`, den Nuclei für einen unaufgelösten
  Zeichenketten-Pfadparameter einsetzt, **einem anderen** gehören: Mit gültigem
  Token könnte der Fuzzer über `POST /api/v1/tenants` sonst selbst einen Tenant
  `string` gründen, und jeder Platzhalterpfad antwortete 2xx. Das Seed-Skript
  registriert deshalb vor dem Scan einen zweiten Nutzer mit dem Anzeigenamen
  `string`, dessen persönlicher Tenant den Slug belegt, und bricht ab, wenn er
  ihn nicht hält; eine spätere Gründung oder Umbenennung erhält `string-2`. Die Kontrolle misst
  auf der Seite des Backends und hängt nicht davon ab, **warum** Nuclei eine
  Eingabe verwirft. Verfehlt ein Durchgang eines von beiden, scheitert sein
  Schritt mit einem Satz, der es sagt, und seine SARIF-Datei wird wie die eines
  nicht beendeten Durchgangs verworfen.
- Untergrenze der 2xx-Antworten auf Tenant-Routen: schneller Durchgang
  **1 300**, zeitbasierter Durchgang **135**, jeweils rund die Hälfte des
  kleineren der beiden gemessenen Werte (schnell 2 632 und 2 610, zeitbasiert
  271 und 296; Läufe 49154676008 und 49158461390). Gemessen wurden sie, als
  der Fixture-Nutzer noch Lead war; als Grower bekommt er auf den
  Verwaltungs- und Lead-Routen 403 statt 2xx. Der Lauf 49171961340 mit dem
  Grower zählte 2 597 bzw. 260 Tenant-2xx; die Untergrenzen bleiben damit
  bei rund der Hälfte. Beide Lead-Läufe zählten null
  401 auf Tenant-Routen; von den Anfragen auf Tenant-Routen (73 188 bzw. 73 322
  schnell, 5 626 bzw. 5 579 zeitbasiert) antwortete der Rest mit 4xx auf die
  gefuzzten Eingaben. Auch der zeitbasierte Durchgang erreicht also Handler.
- **Ausgelassene Route:** `POST /api/v1/tenants/{tenant_slug}/leave` wird vor
  dem Scan aus dem Dokument entfernt. Die Route braucht weder Rolle noch Body;
  eine einzige Anfrage nimmt dem Fixture-Nutzer die Mitgliedschaft, und jede
  spätere Antwort ist 403. Ob Nuclei sie sendet, schwankt von Lauf zu Lauf.
  Preis: Der Scan prüft diese Route nicht. Fehlt sie im Dokument, bricht die
  Konvertierung ab, statt eine umbenannte Route durchzulassen.
- `test_nuclei_openapi_scan_reaches_fixtures.py` hält die Verdrahtung: jeder
  `-input-mode openapi`-Scan sendet `-H` mit der Datei aus `$RUNNER_TEMP`, die
  ein früherer Schritt desselben Jobs schreibt, ist von Basislinie und
  Reach-Prüfung eingerahmt (Untergrenze mindestens 1), und die Tokenlaufzeit
  deckt die Schritt-Limits.
- Bekannte Lücke: Die Alias-Fixtures `key` (= Durchlauf-Key) und `tenant_key`
  (= Tenant-Slug) setzen den Wert auch dort ein, wo ein anderer Ressourcentyp
  gemeint ist; solche Routen antworten 404 oder 403, ihre Handler-Logik bleibt
  unerreicht. Die Aliase bleiben: Die Tenant-2xx sind da, und eine
  Aufschlüsselung je Routenmuster wurde nicht erhoben. Sie steht aus, bevor
  die Aliase entfernt oder ersetzt werden.
- Ein Fuzzer mit gültigem Token kann zustandsändernde Operationen treffen
  (`logout-all`, Löschungen). Vorab wird **nichts** aus dem Dokument gefiltert
  (Betreiberentscheidung 2026-12-13); die Token-Probe nach dem Durchgang zeigt,
  ob das Token den Durchgang überlebt hat. In beiden ersten Läufen antwortete
  die Probe nach jedem Durchgang mit 200. Im dritten Lauf (49163006923) nahm
  der Fuzzer dem Lead den Tenant weg: `PATCH /api/v1/tenants/{tenant_slug}`
  antwortete etwa neun Sekunden nach dem Start mit 200 und benannte den Tenant
  um. Die Umbenennung leitet den Slug neu ab
  (`TenantService.update_tenant`), und jede weitere Anfrage auf
  `/t/nuclei-fixture/…` bekam 403 wie ein unbekannter Slug
  (`get_current_tenant`). Antwortet die Probe nicht mit 200, liest die
  Reach-Prüfung die Tenant-Liste des Nutzers (`GET /api/v1/tenants`) und nennt
  die Ursache. Bei 403 unterscheidet sie: Tenant umbenannt, Mitgliedschaft
  weg oder ein 403 der Route selbst; ist die Liste nicht lesbar, sagt sie das. Bei 401 ist das Token abgelaufen oder
  widerrufen, ohne Antwort ist das Backend weg.
- **Grower statt Lead (Betreiberentscheidung 2026-12-13).** Der scannende
  Nutzer ist im Fixture-Tenant `grower` ohne `admin_scopes`; Eigentümer und
  Lead ist ein zweiter Nutzer, dessen Token nirgends gespeichert wird. Weil sie
  den Management-Scope verlangen, weisen diese Routen den Scanner ab: Umbenennen und Löschen
  des Tenants, Rollenwechsel und Entfernen von Mitgliedern, Einladungen,
  Tenant-Exporte und Löschaufträge. Löschen von Fachdaten bleibt Leads
  vorbehalten. Lesen und Schreiben der Fachdaten bleibt dem Scanner offen.
  **Bewusst in Kauf genommen:** Verwaltungs-, Lösch- und Lead-Routen prüft der
  Scan nur noch als Abweisung (403), nicht ihre Handler-Logik.
  Verbleibendes Risiko: `POST /api/v1/tenants/{tenant_slug}/leave` steht jedem
  Mitglied ohne Management-Scope offen, also auch dem Grower, und würde die
  Mitgliedschaft beenden. Dass sie bisher unberührt blieb, ist **beobachtet,
  nicht gesichert**: In den vier authentifizierten Läufen bisher (49154676008,
  49158461390, 49163006923, 49171961340) schickte Nuclei an diese Route keine
  POST-Anfrage, nur GET (405). Sie hat keinen Body und keinen
  Query-Parameter, an dem die DAST-Templates ansetzen. Das hängt am Pin der
  Templates. Ein Template, das Header variiert, ließe den Pfad unverändert,
  und `-H` gibt jeder solchen Anfrage das gültige Token mit. Ein neuer Pin
  kann die Route also treffen. Fällt die Probe mit „Mitgliedschaft weg“ aus,
  ist diese Route der erste Verdacht. Die Diagnose trennt das von einer
  Umbenennung über die Rolle: Eine Organisation, in der der Scanner `lead`
  ist, hat der Fuzzer mit seinem Token gegründet (`string-2`, `string-3` …);
  sie wird als solche genannt und gilt nicht als umbenannter Fixture-Tenant.
  Als umbenannt gilt nur eine Organisation, in der er Nicht-Lead-Mitglied ist.
- Selbstschädigende Kontorouten ohne Step-up sind geprüft. `PATCH
  /users/me` ändert nur Anzeigename, Avatar, Sprache und Zeitzone.
  `/privacy/restrict` und `/privacy/object` legen nur Einträge an, die der
  Privacy-Dienst liest; der Tenant-Zugriff fragt sie nicht ab. Kontolöschung
  (`DELETE /users/me`, `POST /privacy/erasure`), Passwort- und
  E-Mail-Wechsel verlangen einen Step-up. `logout`/`logout-all` verlangen das
  CSRF-Cookie samt Header. Eine einzelne Sitzung zu widerrufen braucht ihren
  Schlüssel, den Nuclei nicht kennt. Gemessen im dritten Lauf:
  `PATCH /users/me` 23× 200, `/privacy/restrict` und `/privacy/object` mit
  201, ohne dass das Token oder der Tenant-Zugriff verloren ging.

**MUSS**: Beide OpenAPI-Durchgänge laufen mit `-no-mhe`. Ohne die Flagge
überspringt Nuclei einen Host nach 30 Fehlern in Folge, bis eine noch
laufende Anfrage beantwortet wird; gegen fremde, ausgefallene Hosts spart das
Zeit, gegen den eigenen Stack der Lane bedeutet es nur Payloads, die nie
gesendet wurden. Fällt das Backend wirklich aus, zeigt sich das als Fehler
unter der Untergrenze oder als erschöpftes Zeitbudget. Jede gescheiterte
Anfrage steht mit ihrer Ursache im Fehlerprotokoll des Durchgangs
(`openapi-errors.jsonl`, `openapi-time-errors.jsonl`), das mit dem Artefakt
archiviert wird.

**MUSS**: Ein fertiger Scan, bei dem mehr als 1 % der gezählten Anfragen
Fehler waren, sagt das in einer Warnung mit beiden Zahlen. Eine gescheiterte
Probe wurde gesendet und nie beurteilt; die Untergrenze sieht das nicht, solange
genug andere beantwortet wurden. Es bleibt eine Warnung und kein Fehlschlag: Ab
welchem Anteil unbeantworteter Proben ein Scan nicht mehr als fertig gilt, ist
hier nicht entschieden.

**MUSS**: Während des schnellen OpenAPI-Durchgangs zeichnet die Lane die Sicht
des Backends auf und archiviert sie mit dem Artefakt: alle 30 Sekunden die
Antwortzeit der Liveness-Probe, die Zahl der laufenden Anfragen und das
Latenz-Histogramm je Methode, Route und Status (`backend-latency/`), dazu nach
den Durchgängen das Backend-Log mit Zeitstempeln (`backend.log.gz`). Das
Fehlerprotokoll des Scanners sagt, **dass** eine Probe nicht beantwortet wurde;
auf welcher Route und in welchem Zustand des Backends, steht nur dort. Die
Aufzeichnung darf den Schritt nie rot machen: Das Urteil gehört dem Scan. Der
Scan-Stack öffnet dafür den Metrik-Listener des Backends (NFR-007) auf
`127.0.0.1:9090`; er ist ein eigener Listener und keine Route der API, das
Scan-Ziel gewinnt keinen Pfad.

> **Woher die Zahlen kommen (2026-12-12, Issue #3269).** Gemessen mit dem
> gepinnten Nuclei v3.11.1, den gepinnten `dast`-Templates und dem
> OpenAPI-Dokument dieses Repositorys (683 Pfade, 916 Operationen; Nuclei macht
> daraus 887 Ziele und lädt 45 Templates der Stufen High/Critical) gegen einen
> Stub, der jede Anfrage sofort beantwortet: Ein **vollständiger** Scan sendet
> **in der Größenordnung von 120 000 bis 145 000 Anfragen** (zwei Läufe:
> Statistikzähler 121 830 Anfragen in der letzten Zeile des einen, Nucleis
> Schlusszeilen „HTTP connections: 124905 total“ und „145385 total“). Bei den
> früheren 50 Anfragen/s sind das mindestens 40 Minuten — unabhängig davon, wie schnell das Backend antwortet. Nuclei selbst
> kündigt für denselben Scan `total: 69186` an und steht in der letzten Statistikzeile bei 176 % davon; die
> Schätzung des Werkzeugs taugt also nicht als Budgetgrundlage. Das Rate-Limit
> ist Rücksicht gegenüber einem Ziel; das Ziel ist hier ein Stack, den der Job
> selbst auf `127.0.0.1` startet und wieder verwirft.
>
> **Auf dem Runner gemessen (2026-12-12, Lauf 48965314175):** 119 586 Anfragen
> in 470 s, 255 Anfragen/s, 3961 Fehler; der Folgelauf 48970578162 brauchte
> 511 s. Das Budget von 1200 s trägt also. Der Stack beantwortet unter dieser
> Last nicht jede Anfrage zügig — und genau daran scheitert ein Zeit-Orakel
> (nächster Absatz).
>
> **Warum 120 und nicht 300 (2026-12-12, Lauf 49022853524, #3284).** Das
> Backend des Scan-Stacks ist ein einzelner Prozess. Es nutzte über den ganzen
> Durchgang einen Kern voll aus, und sein eigenes Latenz-Histogramm zeigt rund
> 260 bis 277 bediente Anfragen pro Sekunde bei 0,4 bis 1,4 Sekunden
> Bearbeitungszeit je Anfrage (eine halbe Sekunde, solange Timeouts
> auftraten). Nuclei schloss im selben Lauf 260 bis 278 Anfragen pro Sekunde
> ab: Die Grenze war das Backend, die Rate von 300 wurde nie erreicht. Die
> Liveness-Probe wartete früh im Durchgang bis zu 9,6 Sekunden, während die
> Anwendung nur 107 laufende Anfragen meldete: Die Wartezeit entsteht **vor**
> der Anwendung. Ohne eine Rate, die bindet, hält Nuclei offen, was seine
> Templates verlangen — früh im Durchgang mehr, als das Backend in den 10
> Sekunden bis zu Nucleis Timeout abarbeitet: 3 394 unbeantwortete Proben in
> diesem Lauf, 19 211 im Lauf davor. Sie enden, sobald weniger Templates übrig
> sind, bei unveränderter Bedienrate. Eine Rate **unter** der Bedienrate des
> Backends lässt diese Schlange nicht entstehen; das ist eine Folgerung, kein
> Messwert. 120 liegt unter den 144 Anfragen pro Sekunde, die der langsamste
> fertige Lauf unter Stau beantwortet bekam (49010431742: 90 249 in 626 s;
> seine Kapazität ist nicht gemessen), und braucht für die rund 109 000
> Anfragen etwa fünfzehn Minuten.

**MUSS**: Templates, die über die **Antwortzeit** entscheiden, laufen nicht im
schnellen Durchgang. Der OpenAPI-Scan des Merge-Scans besteht aus zwei
Durchgängen, die **nacheinander** laufen, nie gleichzeitig:

| Durchgang | Auswahl | Rate | Gleichzeitig | Budget | Untergrenze |
|---|---|---|---|---|---|
| schnell | alle außer den zeitbasierten (`-exclude-id`) | `-rate-limit 75` | Nuclei-Standard | 1800 s | 60 000 beantwortete Anfragen |
| zeitbasiert | genau die zeitbasierten (`-template-id`) | `-rate-limit 25` | `-c 1 -bulk-size 5 -payload-concurrency 5` (höchstens 25) | 600 s | 4 000 beantwortete Anfragen |

- Die Menge der zeitbasierten Templates wird **je Lauf aus dem gepinnten
  Template-Checkout abgeleitet** (`scripts/security/list-nuclei-time-based-templates.py`),
  nicht als Liste gepflegt: ein Template gilt als zeitbasiert, wenn ein
  `dsl`-Matcher außerhalb eines String-Literals einen Bezeichner verwendet,
  der `duration` enthält (`duration`, `duration_<n>`, `http_duration`,
  `<id>_duration`), oder ein Analyzer `time_delay` gesetzt ist. Die Erkennung
  ist absichtlich weit: ein fälschlich langsames Template kostet Zeit, ein
  fälschlich schnelles meldet Latenz als kritischen Befund. Findet die
  Ableitung nichts, ist eine Datei nicht lesbar, deren Text `duration`
  oder `time_delay` nennt, oder trägt ein zeitbasiertes Template eine `id`,
  die YAML nicht als Zeichenkette liest (`id: 1234`), scheitert der Lauf — eine leere oder unvollständige
  Ausschlussliste wäre wieder der eine Durchgang. Die Aufteilung steht hinter
  dem HTTP-Scan, damit ihr Scheitern nur die OpenAPI-Fläche kostet.
- Derselbe Schritt **beweist die Vereinigung** mit `nuclei -tl`: Die Auswahl
  beider Durchgänge zusammen muss der Auswahl eines einzigen Durchgangs
  entsprechen, und der zeitbasierte Durchgang muss mindestens ein Template
  auswählen. Der Beweis läuft ohne die Suppressions-Flags. Schließt
  `nuclei-suppressions.yaml` **jedes** zeitbasierte Template aus, das der
  langsame Durchgang laden würde, scheitert dieser mit einem Satz, der die
  Suppression nennt; der schnelle Durchgang läuft trotzdem. **Offen**: ob ein
  Durchgang, der nichts zu prüfen hat, als beendet gelten darf — bis zu einer
  Entscheidung ist er rot.
- Vor dem zeitbasierten Durchgang muss der Liveness-Endpunkt des Backends
  dreimal hintereinander in unter 0,5 s mit 200 antworten (höchstens 60
  Sekunden Wartezeit, an der Uhr gemessen); sonst scheitert der Schritt, statt Sleep-Payloads gegen ein
  bereits langsames Backend zu messen.
- Der zeitbasierte Durchgang schreibt ein **eigenes Ergebnispaar**
  (`openapi-time-results.jsonl` / `.sarif`, Code-Scanning-Kategorie
  `nuclei-pr-openapi-time`). Urteil, Artefakt-Upload, Issue-Erstellung und
  das Verwerfen der SARIF-Datei eines nicht beendeten Scans kennen alle drei
  Paare.
- Nuclei schreibt für einen Scan **ohne Treffer keine SARIF-Datei** (gemessen).
  Ein Durchgang, der fertig wurde (Exit 0, im Budget, Untergrenze erreicht) und
  nichts fand, bekommt deshalb vom Runner eine SARIF-Datei ohne Ergebnisse
  (`--empty-sarif`), damit seine Code-Scanning-Kategorie aufgefrischt wird und
  Alerts schließen, die der Scan nicht mehr reproduziert. Ein abgebrochener
  oder unter der Untergrenze beendeter Durchgang bekommt keine. Der Scan-Job
  erzeugt die leeren Dateien, wie die der HTTP-Fläche, nur bei `push`. Eine
  Sicherheitsgrenze ist diese Prüfung **nicht**: Bei einem per
  `workflow_dispatch` gestarteten Scan eines Pull Requests stammen die
  Skripte, denen sie Argumente übergibt, aus dem Pull Request. Dass ein
  solcher Scan keine Alerts schließt oder öffnet, hält das Push-Gate auf dem
  Job `report-findings` (§4.1, #3282): Bei einem Dispatch wird gar nichts
  hochgeladen.
- Am Orakel wird **nichts abgeschwächt**: kein Matcher geändert, kein
  Statuscode gefiltert, kein Eintrag in `nuclei-suppressions.yaml`. Meldet der
  langsame Durchgang weiterhin Treffer, ist der Lauf rot — dann mit Befunden,
  die eine Triage verdienen.

`test_nuclei_scans_are_bounded.py` hält die Form: jeder `-dast`-Scan schließt
die zeitbasierte Menge aus oder führt genau sie aus, beide Durchgänge beziehen
dieselbe, vom Ableitungsskript erzeugte Menge, der zeitbasierte liegt bei
höchstens 50 Anfragen/s und höchstens 50 gleichzeitigen Anfragen
(`-c` × `-bulk-size` × `-payload-concurrency`), und jede
Ergebnisdatei ist allen nachgelagerten Schritten bekannt.

> **Warum zwei Durchgänge (2026-12-12, Issue #3269).** Die ersten beiden
> Läufe, die überhaupt fertig wurden, endeten rot: 100 Treffer von
> `time-based-sqli` (Critical) im Lauf 48965314175, 235 im Lauf 48970578162.
> Jede getroffene Antwort war ein `HTTP/1.1 401`, die Payloads waren
> MySQL-`SLEEP(7)` gegen ein ArangoDB-Backend, die Treffer verteilten sich auf
> rund 50 fachfremde Endpunkte, und ihre Zahl schwankte zwischen zwei Läufen
> fast gleichen Codes. Das Template meldet einen Treffer, wenn eine Antwort 7
> bis 16 Sekunden braucht; bei 255 Anfragen/s tun das einige Antworten ohnehin.
> Ein Zeit-Orakel ist nur gültig, solange die normale Antwortzeit weit unter
> seiner Schwelle liegt.
>
> **Welche Templates das sind.** Im gepinnten Checkout (Commit `e7a2f7f026`,
> 251 Templates unter `dast/`) erkennt die Ableitung drei: `time-based-sqli`,
> `unix-command-injection`, `windows-command-injection`. Die beiden
> Command-Injection-Templates tragen den Tag `fuzz`, den Nucleis
> Standard-Ignore-Liste ausschließt; von den 45 geladenen Templates ist heute
> also genau eines zeitbasiert. `nuclei -tl` wählt mit den Filtern des Lanes
> 46 Templates aus, 45 ohne die Menge und 1 mit ihr; die Scans laden je eines
> weniger als die Liste, weil sie ein Headless-Template mitzählt, das der
> OpenAPI-Scan nicht ausführt.
>
> **Woher Rate und Budget kommen.** Gegen einen Stub sendet der zeitbasierte
> Durchgang 8015 bis 8060 Anfragen und braucht bei 25 Anfragen/s und 100 ms künstlicher
> Antwortzeit 323 s (8017 Anfragen), ohne Treffer. Mit einem Stub, der nur bei
> `SLEEP(7)`-Payloads auf einem Pfadbereich 8 s schläft, meldet derselbe
> Durchgang 7 Treffer, alle in diesem Bereich (Positivkontrolle). 25 Anfragen/s ist die Hälfte
> dessen, was der HTTP-Scan demselben Stack mit 10 Fehlern auf 9105 Anfragen
> zumutet, und ein Zehntel der Rate, bei der die Fehltreffer entstanden.
>
> Der erste Lauf beider Durchgänge gegen den echten Stack (48985806950) endete
> grün: Der zeitbasierte Durchgang zählte 8 026 Anfragen in 323 Sekunden, ohne
> Fehler und ohne Treffer; die Untergrenze von 4 000 ist die Hälfte davon.
>
> Der erste Lauf mit `-no-mhe` (49010431742) endete grün: Der schnelle
> Durchgang zählte 109 460 Anfragen und 19 211 Fehler, also mindestens 90 249
> beantwortete; der zeitbasierte 8 019 ohne Fehler. Das Fehlerprotokoll des
> schnellen Durchgangs hat 18 980 Einträge, jeder ein Timeout beim Warten auf
> die Antwort-Header, verteilt über 5 934 Eingaben und alle 44 Templates; nach
> 7:30 von 10:26 Minuten kam keiner mehr hinzu.
>
> Der erste Lauf mit `-rate-limit 120` (49033205002) bestätigt die Herleitung
> oben: Der schnelle Durchgang zählte 108 814 Anfragen in 15:17 Minuten ohne
> einen Fehler, das Fehlerprotokoll ist leer, und die Liveness-Probe
> antwortete in allen 31 Stichproben in höchstens 0,40 Sekunden bei höchstens
> 13 laufenden Anfragen (#3284). Ein Lauf ist eine dünne Grundlage; die Warnung
> ab 1 % Fehlern zeigt, wenn ein langsamerer Runner die Rate nicht trägt. Alle
> bis hierher genannten Läufe waren unauthentifiziert gegen Platzhalterpfade,
> die mit 401 antworteten (im schnellen Durchgang nach 0,4 bis 1,4 Sekunden).
>
> **Authentifiziert gemessen (#3273, 2026-12-13).** Seit #3273 erreichen die
> Anfragen Handler und Datenbank. Zwei Läufe, beide noch mit `-rate-limit 120`
> und 1200 s:
>
> | Lauf | Durchgang | Dauer | Anfragen / Fehler | mind. beantwortet | Tenant-2xx / 401 / gesamt | Token-Probe |
> |---|---|---|---|---|---|---|
> | 49154676008 (grün) | schnell | 942 s | 108 971 / 5 719 (5,2 %) | 103 252 | 2 632 / 0 / 73 188 | 200 |
> | 49154676008 | zeitbasiert | 323 s | 8 022 / 0 | 8 022 | 271 / 0 / 5 626 | 200 |
> | 49158461390 (**rot**) | schnell | Budget überschritten (Exit 124, bei 19:30) | 107 404 / 12 899 | 94 505 | 2 610 / 0 / 73 322 | 200 |
> | 49158461390 | zeitbasiert | 329 s | 8 017 / 0 | 8 017 | 296 / 0 / 5 579 | 200 |
>
> Die Backend-Seite (`backend-latency/live.tsv`): Im ersten Lauf lagen 7 von
> 29 Stichproben der Liveness-Probe bei 5 s oder mehr, eine lief in den
> Timeout, und es waren höchstens 383 Anfragen gleichzeitig in Bearbeitung.
> Im zweiten Lauf lagen 11 von 36 Stichproben bei 5 s oder mehr, 4 waren
> nicht 200, und es waren bis zu 463 Anfragen in Bearbeitung. 429-Antworten
> zählte der erste Lauf im Delta rund 329, ein vernachlässigbarer Anteil. Der
> Platzhalter-Tenant `string` gehörte in beiden Läufen dem zweiten Nutzer, und
> das Artefakt enthielt kein Token (Schwärzung: 0 Fundstellen; `grep "Bearer
> ey"` einschließlich `backend.log.gz`: 0).
>
> Daraus folgt: Authentifizierte Anfragen kosten das Backend mehr als die
> 401-Antworten davor. Bei 120 entsteht die Schlange aus #3284 wieder; der
> Durchgang bleibt weder unter 1 % Fehlern noch zuverlässig im Budget.
> Beantwortet wurden etwa 110 Anfragen pro Sekunde im grünen Lauf (mit
> Fehlern) und etwa 81 im roten, während sich die Schlange bildete. Die neue
> Rate von **75** liegt unter dem kleineren der beiden Werte. Für die rund
> 109 000 Anfragen braucht der Durchgang damit etwa 1 453 s, also gut 24
> Minuten. Das Budget steigt auf **1800 s** (rund 24 % Reserve), das
> Schritt-Limit auf 32 Minuten und das Job-Limit auf **69** Minuten. Die
> Tokenlaufzeit von 60 Minuten deckt die Schritt-Limits vom Seeding bis zum
> zeitbasierten Durchgang (53 Minuten) weiterhin. Die Untergrenzen von 60 000
> bzw. 4 000 beantworteten Anfragen bleiben; der zeitbasierte Durchgang lief
> in beiden Läufen fehlerfrei und mit unveränderter Dauer.
>
> **Verifikationslauf bei 75 (49163006923, rot).** Die Rate trägt: Der
> schnelle Durchgang brauchte 1 462 von 1 800 s für 108 811 Anfragen ohne
> einen Fehler. Die Liveness-Probe lag in keiner der 49 Stichproben bei 5 s
> oder darüber, und es waren höchstens 13 Anfragen gleichzeitig in
> Bearbeitung, also keine Schlange. Der zeitbasierte Durchgang brauchte 322 s
> für 8 020 Anfragen ohne Fehler. **Rate 75 und Budget 1800 s sind damit
> gemessen.** Die Reach-Prüfung brach dagegen ein: 9 Tenant-2xx im schnellen
> Durchgang (Untergrenze 1 300), 0 im zeitbasierten, und die Probe bekam nach
> beiden 403. Ursache laut `backend.log`: Um 21:05:09,5, etwa neun Sekunden
> nach dem Start, antwortete `PATCH /api/v1/tenants/{tenant_slug}` mit 200
> und benannte den Fixture-Tenant um. Bei 120 war diese Anfrage nie
> durchgegangen, deshalb zeigten die ersten beiden Läufe das nicht. Folge ist
> das Grower-Modell oben.
>
> **Verifikationslauf mit Grower (49171961340, grün):** Der Seed meldete
> `fixture user: grower in nuclei-fixture (owner: nuclei-owner@kamerplanter.example)`.
> Der schnelle Durchgang brauchte 1 478 von 1 800 s für 108 838 Anfragen mit
> 2 Fehlern; 2 597 Tenant-2xx (Untergrenze 1 300), null 401 von 73 091
> Anfragen auf Tenant-Routen. Der zeitbasierte Durchgang brauchte 344 s für
> 8 024 Anfragen ohne Fehler; 260 Tenant-2xx (Untergrenze 135), null 401 von
> 5 529. Die Probe bekam nach beiden Durchgängen 200. Keine der 48
> Liveness-Stichproben lag bei 5 s oder darüber, höchstens 44 Anfragen waren
> gleichzeitig in Bearbeitung. In `backend.log` steht dreimal
> `DELETE /api/v1/tenants/{tenant_slug}` mit 403, kein erfolgreiches
> `PATCH` darauf und kein `POST …/leave`. Im Artefakt kommt kein Token vor.
> Damit sind Grower-Modell und Untergrenzen gemessen.

### 4.4 Lokale Ausführung

**MUSS**: Entwickler können Nuclei lokal mit identischer Konfiguration ausführen:

```bash
# Wrapper-Skript: scripts/security/nuclei-local.sh
./scripts/security/nuclei-local.sh --profile pr   # PR-Gate-Profil
./scripts/security/nuclei-local.sh --profile full # Vollständig
```

**SOLL**: Pre-Commit-Hook läuft `nuclei -validate -t tests/security/nuclei-templates/` für eigene Templates.

---

## 5. Akzeptanzkriterien & Build-Gate

### 5.1 Severity-Schwellen

**MUSS**: Build-Gate-Verhalten pro Severity-Klasse:

| Severity | Merge-Scan (advisory) | Nightly | Aktion |
|---|---|---|---|
| **Critical** | Rot + Issue | Rot + Issue + Page | Hotfix-Branch, Triage sofort |
| **High** | Rot + Issue | Rot + Issue | Triage in 24 h |
| **Medium** | Warn | Warn + Issue | Triage in 7 Tagen |
| **Low** | Info | Info | Backlog, kein SLA |
| **Info** | Sammeln | Sammeln | Reine Inventarisierung |

> **Kein Merge-Block.** Frühere Fassungen dieser Tabelle trugen für Critical und
> High „Block / PR-Merge unmöglich". Das galt nie: der Nuclei-Kontext ist in
> `.github/settings.yml` nicht als *required* geführt, und der Scan läuft seit
> dem 2026-08-07 ohnehin nach dem Merge (§4.1). Eine Promotion zu *required* wird
> nach NFR-018 §4 an gemessener Historie begründet — nicht durch eine Zeile in
> dieser Tabelle.

**MUSS**: Critical-Findings auf Staging triggern eine sofortige Benachrichtigung im `#security-alerts`-Channel.

### 5.2 Time-to-Patch SLAs

| Severity | SLA Erkennung → Patch | Verantwortlich |
|---|---|---|
| Critical | 24 Stunden | Maintainer + Security-Officer |
| High | 7 Tage | Verantwortliches Team |
| Medium | 30 Tage | Reguläres Sprint-Backlog |
| Low | Best-Effort | Backlog |

### 5.3 Coverage-Akzeptanzkriterien

**MUSS**: Folgende Mindest-Coverage gilt — verifizierbar durch CI-Reports:

- ≥ 95 % der Templates der Kategorien `exposure`, `misconfiguration`, `default-login` werden ausgeführt (kein Filter-Ausschluss).
- 100 % der eigenen Templates unter `tests/security/nuclei-templates/` werden ausgeführt.
- 100 % der per OpenAPI deklarierten API-Routen sind im OpenAPI-Scan abgedeckt.

---

## 6. Triage & Findings-Management

### 6.1 False-Positive-Suppression

**MUSS**: Suppressions werden in einer versionierten Datei `tests/security/nuclei-suppressions.yaml` gepflegt:

```yaml
# tests/security/nuclei-suppressions.yaml
version: 1
suppressions:
  - template_id: tech-detect-fastapi
    reason: "Tech-Stack ist projektintern bekannt; nicht sicherheitskritisch."
    expires: 2026-12-31
    approved_by: security-officer

  - template_id: cors-misconfig
    matched_url: "http://localhost:5173/api/v1/health"
    reason: "Dev-Only-Setup; Staging und Prod nutzen Same-Origin via Ingress."
    expires: 2026-06-30
    approved_by: maintainer
```

**MUSS**: Jede Suppression hat:
- Begründung (`reason`)
- Ablaufdatum (`expires`, max. 12 Monate)
- Freigabe (`approved_by`)

**MUSS**: Nuclei wird mit `-exclude-id <id>` und `-exclude-matchers` aus dieser Datei aufgerufen — automatisch generiert via `scripts/security/build-nuclei-flags.sh`.

**SOLL**: Abgelaufene Suppressions führen in CI zu einem Warning-Job, der nach 30 Tagen Karenz zum Fail-Job wird.

### 6.2 Triage-Workflow für neue Findings

```
┌──────────────────────────────────────────────────────────────────┐
│  Nightly-Scan findet neues High/Critical-Finding                 │
└──────────────────┬───────────────────────────────────────────────┘
                   │
         ┌─────────▼──────────┐
         │  GitHub-Issue      │  ── Label: security, nuclei, severity-XX
         │  automatisch       │  ── Assignee: rotierender Security-Owner
         │  geöffnet          │  ── Body: Template-ID, URL, Snippet
         └─────────┬──────────┘
                   │
         ┌─────────▼──────────┐
         │  Security-Owner    │  ── Bestätigt oder lehnt ab
         │  triagiert         │  ── Bei FP: Suppression-PR
         │  innerhalb 24 h    │  ── Bei TP: Fix-Branch erstellen
         └─────────┬──────────┘
                   │
         ┌─────────▼──────────┐
         │  Fix gemerged      │  ── Issue schließt automatisch,
         │  → Re-Scan         │     sobald nächster Scan negativ
         └────────────────────┘
```

**MUSS**: Alle Issues haben Pflicht-Label `security`, `nuclei` und `severity-{critical|high|medium|low}`.

### 6.3 GitHub Code Scanning Integration

**MUSS**: SARIF-Reports werden in GitHub Code Scanning hochgeladen — damit Findings:
- Direkt im PR-Diff sichtbar sind (Inline-Annotations)
- In `Security` → `Code scanning alerts` zentral landen
- Über die GraphQL-API abrufbar sind (für Dashboards)

---

## 7. Reporting & Aufbewahrung

### 7.1 Artefakt-Aufbewahrung

| Artefakt | Aufbewahrungsfrist | Speicherort |
|---|---|---|
| `results.jsonl` (PR-Gate) | 90 Tage | GitHub Actions Artifacts |
| `results.sarif` (PR-Gate) | 90 Tage | GitHub Code Scanning + Artifacts |
| `results.jsonl` (Nightly) | 365 Tage | S3-Bucket `kamerplanter-security-reports` |
| `results.sarif` (Nightly) | 365 Tage | GitHub Code Scanning + S3 |
| Konsolidierter Markdown-Report | 365 Tage | S3 + `#security-alerts` |

**MUSS**: Reports werden mit `commit_sha`, `run_id`, `timestamp` und `target_url` getaggt.

### 7.2 KPIs

**SOLL**: Monatlicher Security-KPI-Report mit folgenden Metriken:

| Metrik | Zielwert |
|---|---|
| Offene Critical-Findings | 0 |
| Offene High-Findings | 0 |
| Mean-Time-to-Detect (MTTD) Critical | < 24 h |
| Mean-Time-to-Patch (MTTP) Critical | < 24 h |
| Mean-Time-to-Patch (MTTP) High | < 7 Tage |
| Anzahl aktiver Suppressions | trendbeobachtet |
| Anteil abgelaufener Suppressions | 0 |

---

## 8. Akzeptanzkriterien

### Definition of Done

- [ ] **Template-Setup**
    - [ ] `tests/security/nuclei-templates/` enthält die in §3.2 gelisteten Pflicht-Templates
    - [ ] Alle eigenen Templates validieren mit `nuclei -validate`
    - [ ] `nuclei_templates_commit` in `.github/renovate-pins.yaml` ist auf einen Commit-SHA gepinnt und wird von jeder Scan-Lane direkt geholt (kein Tag wird zur Scan-Zeit aufgelöst)
- [ ] **CI-Integration**
    - [ ] `.github/workflows/security-nuclei-postmerge.yml` läuft auf jedem Merge nach `develop`, der die deployte Fläche berührt (§4.1)
    - [ ] Die Lane erreicht ihr Urteil: über die letzten 20 Läufe ist **kein** Lauf mit `cancelled` beendet (`gh run list --workflow security-nuclei-postmerge.yml --limit 20 --json conclusion`)
    - [ ] Der `push`-Trigger feuert nachweislich nach automerge-Merges (GITHUB_TOKEN-Loop-Guard, siehe Workflow-Kopf)
    - [ ] `.github/workflows/security-nuclei-nightly.yml` läuft täglich gegen einen selbst gestarteten ephemeren Stack (§4.2)
    - [ ] Ein Nightly-Lauf hat nachweislich einen Scan **ausgeführt** — nicht nur grün oder rot gemeldet: `results.jsonl` liegt als Artefakt vor
    - [ ] OpenAPI-Scan ist Teil des Merge-Scan-Workflows
    - [x] Der OpenAPI-Scan liest seine Fixtures und läuft authentifiziert; jeder Durchgang belegt mit der Reach-Prüfung (2xx auf Tenant-Routen, Token danach gültig), dass er die Handler erreicht hat (§4.3, #3273)
    - [ ] Jeder Scan-Schritt des Merge-Scans läuft unter einem eigenen Zeitbudget; ein überzogener Scan endet `failure` mit hochgeladenen Artefakten, und das Job-Limit liegt mindestens zehn Minuten über der Summe der Budgets (§4.1, `test_nuclei_scans_are_bounded.py`)
    - [ ] Zeitbasierte Templates laufen im Merge-Scan nur im eigenen Durchgang mit niedriger Rate; die Menge wird aus dem Template-Checkout abgeleitet, die Vereinigung beider Durchgänge je Lauf bewiesen (§4.3)
    - [ ] Der Merge-Scan scheitert bei High/Critical-Findings **und** wenn gar keine Ergebnisdatei entstanden ist
- [ ] **Reporting**
    - [ ] SARIF-Reports werden in GitHub Code Scanning hochgeladen
    - [ ] Nightly-Reports werden in S3 archiviert (365 Tage)
    - [ ] PR-Reports sind 90 Tage als Action-Artifact verfügbar
- [ ] **Triage**
    - [ ] `tests/security/nuclei-suppressions.yaml` ist initial leer und commited
    - [ ] Neue Findings öffnen automatisch GitHub-Issues mit Pflicht-Labels
    - [ ] Security-Owner-Rotation ist im Repository dokumentiert
- [ ] **SLAs**
    - [ ] Critical: 24 h Patch-SLA dokumentiert und kommuniziert
    - [ ] High: 7 Tage Patch-SLA dokumentiert und kommuniziert
- [ ] **Lokaler Workflow**
    - [ ] `scripts/security/nuclei-local.sh` existiert und funktioniert mit `--profile pr`/`--profile full`
    - [ ] Pre-Commit-Hook validiert eigene Templates
- [ ] **Dokumentation**
    - [ ] Pflicht-Template-Sets in §3.1 sind aktuell
    - [ ] Eigene Templates in §3.2 sind dokumentiert und referenziert
    - [ ] Triage-Workflow ist in `docs/security/nuclei-triage.md` ausführlicher beschrieben

---

## 9. Abhängigkeiten

### 9.1 Technische Abhängigkeiten

| Abhängigkeit | Typ | Beschreibung |
|---|---|---|
| **NFR-007** (Betriebsstabilität) | Voraussetzung | Staging-Umgebung muss reproduzierbar deploybar sein |
| **NFR-008** (Teststrategie) | Ergänzung | NFR-014 ist eine eigene Stufe in der Test-Pyramide (Security-Layer) |
| **NFR-008a** (E2E-Selenium) | Ergänzung | Authentifizierte Flows werden über Selenium etabliert; Nuclei prüft auf statischer Ebene |
| **NFR-009** (Dependency-Management) | Ergänzung | NFR-009 schützt Code, NFR-014 schützt Deployment |
| **NFR-015** (OWASP ZAP) | Ergänzung | Tiefere DAST-Analyse — Nuclei deckt Breite, ZAP deckt Tiefe |
| **GitHub Actions** | Infrastruktur | Workflow-Runner, SARIF-Upload, Code Scanning |
| **S3-Bucket** `kamerplanter-security-reports` | Infrastruktur | Langzeit-Archivierung Nightly-Reports |
| **Skaffold / docker-compose.ci.yml** | Infrastruktur | Ephemeral-Stack für PR-Gate |

### 9.2 Externe Abhängigkeiten

| Abhängigkeit | Typ | Risiko | Mitigation |
|---|---|---|---|
| **ProjectDiscovery Nuclei** | Open-Source-Tool | Tool wird nicht mehr gepflegt | Pinning auf bekannte stabile Version, Templates lokal versioniert |
| **`projectdiscovery/nuclei-templates`** | Template-Repo | Breaking Changes in Template-Struktur | Pinning auf SHA, Renovate kontrollierter Update-Pfad |
| **`projectdiscovery/nuclei-action`** | GitHub Action | Action-Repo verschwindet | Self-hosted Fallback via `nuclei`-Binary |
| **GitHub Code Scanning** | SaaS | Dienstausfall blockiert PR-Annotations | Lokale SARIF-Auswertung als Fallback |

---

## 10. Risiken bei Nicht-Einhaltung

| Risiko | Auswirkung | Wahrscheinlichkeit | Mitigation |
|---|---|---|---|
| **Information Disclosure durch ungeprüfte Endpunkte** | Leak von `.env`, JWT-Tokens, Tenant-IDs → DSGVO-Verstoß, Vertrauensschaden | Hoch | NFR-014 PR-Gate, Pflicht-Template-Sets |
| **Bekannte CVEs in eingesetzten Frameworks unentdeckt** | Ausnutzung publik dokumentierter Schwachstellen | Mittel | Nightly-Scan mit `cves`-Tag, NFR-009 als zusätzliche Ebene |
| **Default-Logins in mit-deployten Tools** | Vollständige Übernahme administrativer Komponenten | Mittel | Pflicht-Aktivierung `default-logins`-Templates |
| **Fehlende Security-Headers** | XSS-Filter, MIME-Sniffing-Angriffe, Clickjacking | Hoch | Eigenes Template `kamerplanter-security-headers.yaml` |
| **CORS-Misconfiguration** | Cross-Origin-Datenzugriff auf authentifizierte APIs | Mittel | Eigenes Template `kamerplanter-cors-misconfig.yaml` |
| **Source-Maps in Produktion** | Vollständige Frontend-Logik öffentlich, einschließlich API-Aufrufe | Mittel | Eigenes Template `kamerplanter-source-map.yaml` |
| **False-Positive-Müdigkeit (Alert Fatigue)** | Echte Findings werden ignoriert | Mittel | Triage-Workflow mit verpflichteten Suppression-Begründungen und Ablaufdaten |

---

**Dokumenten-Ende**

**Version**: 1.1
**Status**: Genehmigt
**Letzte Aktualisierung**: 2026-04-28
**Review**: Genehmigt
**Genehmigung**: Genehmigt (2026-06-11)
