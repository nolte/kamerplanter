# CI/CD-Pipeline

Die Kamerplanter-CI/CD-Pipeline läuft vollständig auf **GitHub Actions**. Sie umfasst automatische Qualitätsprüfungen für Backend und Frontend, das Bauen und Veröffentlichen von Container-Images sowie die automatisierte Helm-Chart-Publikation. Ein Release stößt ein Maintainer von Hand an; danach laufen alle Schritte automatisch in der richtigen Reihenfolge ab.

---

## Voraussetzungen

- Schreibzugriff auf das GitHub-Repository (`nolte/kamerplanter`)
- Kein manuelles Einrichten von Secrets notwendig — alle Workflows nutzen das automatisch verfügbare `GITHUB_TOKEN`
- Container-Images werden in die **GitHub Container Registry (GHCR)** unter `ghcr.io/nolte/` gepusht

---

## Branch-Strategie

```
feature/* ──► develop ──► (Release-Tag v*) ──► main
```

| Branch | Zweck |
|--------|-------|
| `feature/*` | Entwicklungsarbeit; CI läuft bei Pull Requests auf `develop` |
| `develop` | Integrationsbranch; löst CI und Image-Build aus |
| `main` | Repräsentiert den aktuell stabilen Release-Stand; wird nach jedem Release automatisch aktualisiert |

!!! note "Hinweis"
    `main` wird nicht direkt für die Entwicklung verwendet. Commits landen über `develop` und Git-Tags auf `main`. Der Workflow `release-cd-refresh-master.yml` übernimmt diesen Schritt automatisch nach einem veröffentlichten Release.

---

## Übersicht der Workflows

| Datei | Auslöser | Zweck |
|-------|---------|-------|
| `backend.yml` | Push/PR auf `develop`, Pfad `src/backend/**` | Lint + Tests Backend |
| `frontend.yml` | Push/PR auf `develop`, Pfad `src/frontend/**` | Lint + Tests + Build Frontend |
| `docker-publish.yml` | Push auf `develop` oder `v*`-Tag | Container-Images + Helm-Chart bauen und publizieren |
| `skaffold-verify.yml` | PR auf `develop`, Pfad `skaffold.yaml`, `helm/**`, Dockerfiles | Helm-Lint + Skaffold-Diagnose |
| `release-drafter.yml` | Push auf `develop` | Release-Notes-Entwurf automatisch aktualisieren |
| `release-publish.yml` | **Nur manuell** (`workflow_dispatch`) | Einen Release-Entwurf veröffentlichen — der einzige Schritt, der ein Release entstehen lässt |
| `release-cd-deliver-docs.yml` | Veröffentlichtes Release | MkDocs-Dokumentation auf GitHub Pages deployen |
| `release-cd-refresh-master.yml` | Veröffentlichtes Release | `main`-Branch auf den Release-Stand aktualisieren |
| `release-lag.yml` | Zeitplan, täglich 09:00 UTC (+ manuell) | Meldet, wenn `develop` Commits trägt, die kein **veröffentlichtes** Release enthält |
| `renovate-health.yml` | Zeitplan, täglich 09:20 UTC (+ manuell) | Liest das Dependency Dashboard (#12) und meldet, wenn Renovate ein Problem berichtet oder die Manager-Inventur abweicht; fragt außerdem die Registries, wann das Repository hinter jedem gepinnten Fremd-Image zuletzt einen Tag erhalten hat |
| `lane-inputs.yml` | wöchentlich auf `develop`, manuell | Misst, welche Dateien die gefilterten Jobs lesen, vergleicht mit `.github/lane-inputs/` und schlägt Abweichungen als Bot-Pull-Request vor ([Details](#lane-inputs)) |
| `reach-audit.yml` | wöchentlich (sonntags 02:43 UTC), manuell | Führt die Capability-Reach-Audit einschließlich der T2-Proben mit vollem Stack auf einem Runner aus; beratend, kein Merge-Gate ([Details](#reach-audit)) |

---

## Zuständigkeit je Pflicht-Check {#zustaendigkeit-pflicht-checks}

Vier Checks muss jede Pull Request bestehen, bevor sie nach `develop` gemergt wird. Diese Tabelle zeigt, welcher Workflow und Job sie liefert und wie sie bei *jeder* Pull Request melden – ein Pflicht-Check, der nie meldet, bleibt auf „Pending“ und blockiert den Merge.

| Pflicht-Check | Workflow / Job | Auslöser | Meldung bei jeder Pull Request |
|---------------|----------------|----------|-------------------------------|
| `static / Static CI Tests` | `build-static-tests.yaml` / `static` (wiederverwendbarer pre-commit-Lauf) | `push` auf alle Branches, kein `paths:` | läuft immer |
| `lint-test-build (22)` | `frontend.yml` / `lint-test-build` | `pull_request` ohne `paths:` | Der Job läuft immer; die Schritte sind über einen Relevanz-Filter (`RUN_FRONTEND`) geschaltet |
| `Write-route and tree guards` | `backend-guards.yml` / `guards` | `push` auf alle Branches, kein `paths:` | läuft immer, ohne Relevanz-Filter |
| `Integration tests (ArangoDB)` | `backend-guards.yml` / `integration-verdict` | `push` auf alle Branches, kein `paths:` | läuft immer; wertet die Erkennung und die vier parallelen Shards aus |

!!! note "Warum kein Pflicht-Check über `paths:` gefiltert ist"
    Ein Pflicht-Check darf nicht über `paths:` auf Workflow-Ebene gefiltert werden: Wird der Workflow übersprungen, meldet der Check nie und bleibt auf „Pending“, sodass die Pull Request nicht mergebar wird. Deshalb läuft der Job, der den Check meldet, bei jeder Pull Request (bzw. jedem Push). Übersprungen wird nur die teure Arbeit: `lint-test-build (22)` überspringt seine Schritte, `Integration tests (ArangoDB)` seine vier Shards. Das Ergebnis ist dann grün, ohne dass etwas gelaufen wäre. Eine Änderung nur unter `src/backend/tests/unit/` startet die Shards nicht. Fehlgeschlagene, abgebrochene oder unerwartet übersprungene Shards machen den Check rot.

Die Liste der Pflicht-Checks liest du an der Branch-Protection von `develop` ab:

```bash
gh api repos/nolte/kamerplanter/branches/develop/protection \
  --jq '.required_status_checks.contexts'
```

Weitere Workflows (zum Beispiel `backend.yml` mit Lint und Unit-Tests, Coverage, der Job `lighthouse` (Bundle-Budget und Lighthouse CI) oder die Security-Scans) laufen pfadgefiltert und sind beratend; sie blockieren den Merge nicht.

---

## Bewusst belassene Duplikation und warum {#bewusste-duplikation}

Manche Prüfungen laufen an mehr als einer Stelle. Das ist Absicht und kein Versehen; die folgende Tabelle hält fest, warum du sie nicht „aufräumen“ solltest.

| Duplikation | Warum sie bleibt |
|-------------|------------------|
| `static` führt ruff und die Steckbrief-Konsistenz aus, obwohl `backend.yml` sie ebenfalls prüft | `static` ist der ungefilterte Pflicht-Lauf. `backend.yml` ist pfadgefiltert und beratend; ohne die Kopie wäre ruff für jede Änderung außerhalb seiner Pfade ungeprüft. Die Kopie kostet Sekunden. Teure Prüfungen (Frontend-ESLint/tsc, mypy-Ratchet) überspringt `static` angekündigt und verweist auf den zuständigen Lauf. |
| Der Job `lighthouse` (Bundle-Budget und Lighthouse CI) baut das Frontend getrennt von `lint-test-build (22)` | Ein gebrochenes Budget soll sichtbar rot werden, ohne den Pflicht-Check zu verändern und damit Automerge zu blockieren. Würde er dessen Build übernehmen, müsste er zudem hinter dem langen Pflicht-Job warten. Innerhalb des Jobs teilen sich die beiden Performance-Gates einen Build. |
| Einzelne Tests, die Frontend-Dateien oder Skripte lesen, laufen in `backend-guards.yml` und in `backend.yml` | `backend-guards.yml` liefert den Pflicht-Check und läuft auf jedem Push. Die Kopie im Unit-Lauf kostet Sekunden. Die beiden großen Ordner `tests/unit/guards` und `tests/unit/api` laufen dagegen nur noch in `backend-guards.yml`: Sie waren mehr als die Hälfte der Unit-Stufe, und die Schwelle für die Abdeckung gilt für den Lauf ohne sie. |
| `deadcode` (knip) ist ein eigener Job neben den CVE- und Lizenz-Gates | Ein dauerhaft roter beratender Lauf würde sein Rot sonst in die CVE- und Lizenz-Gates tragen. |
| `npm ci` und `uv sync` laufen in mehreren Jobs | Jede Installation sitzt in einem Job, der aus einem der obigen Gründe getrennt bleibt. Alle nutzen den Paket-Cache; Zusammenlegen hieße Jobs zusammenlegen. |

---

## Backend-CI (`backend.yml`)

Der Backend-CI-Workflow läuft bei jedem Push auf `develop` und bei Pull Requests, sofern Dateien unter `src/backend/` geändert wurden.

### Was geprüft wird

1. **Ruff Lint** — prüft den Python-Code auf Stil- und Qualitätsprobleme (`ruff check .`)
2. **Ruff Format** — stellt sicher, dass der Code korrekt formatiert ist (`ruff format --check .`)
3. **Unit-Tests** — führt die Tests unter `tests/unit/` mit pytest parallel aus, ohne `tests/unit/guards` und `tests/unit/api`; diese beiden Ordner laufen im Pflicht-Check `Write-route and tree guards`
4. **Testabdeckung** — misst die Abdeckung im selben Testlauf (kein zweiter Lauf) und lässt den Job unter 60 % fehlschlagen

```yaml title=".github/workflows/backend.yml (vereinfacht)"
jobs:
  lint-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: '3.15'
          allow-prereleases: true

      - name: Install uv
        uses: astral-sh/setup-uv@<sha>
        with:
          # Liest die uv-Version aus [tool.uv].required-version. Kein Workflow
          # schreibt eine uv-Version selbst hin.
          version-file: src/backend/pyproject.toml
          enable-cache: true
          cache-dependency-glob: src/backend/uv.lock

      - name: Install dependencies
        run: |
          uv sync --locked --extra dev
          echo "$PWD/.venv/bin" >> "$GITHUB_PATH"

      - name: Ruff lint
        run: ruff check .

      - name: Ruff format check
        run: ruff format --check .

      - name: Unit tests
        run: task test:backend:unit -- --ignore=tests/unit/guards --ignore=tests/unit/api
```

!!! tip "Lokale Prüfung vor dem Push"
    ```bash
    cd src/backend
    ruff check .
    ruff format --check .
    pytest tests/unit/ -v --tb=short
    ```

### Abhängigkeiten installieren

Die Backend-Abhängigkeiten werden aus `uv.lock` installiert, dem Hash-tragenden Lock, das aus `pyproject.toml` aufgelöst wird (interne Referenz: Dependency-Anforderung NFR-009). Der `[dev]`-Extra enthält pytest, ruff und weitere Entwicklungswerkzeuge:

```bash
uv sync --locked --extra dev
```

---

## Renovate-Gesundheit (`renovate-health.yml`)

Renovate meldet seine eigenen Fehlschläge **nur** im Dependency Dashboard (Issue #12) — nicht als roten Lauf, nicht als fehlende Pull Request. Ein Manager, der nichts mehr findet, sieht genauso aus wie „es gibt nichts zu aktualisieren".

Genau das passierte zwischen dem 02.08.2026 und dem 10.09.2026: Renovates `pip-compile`-Manager extrahierte sechs Wochen lang **nichts**, die Backend-Locks alterten unangetastet, und alle Lanes blieben grün. Das einzige Signal war eine Zeile `⚠️ WARN: pip-compile error` im Dashboard.

Der Workflow liest deshalb täglich den Body von #12 und vergleicht:

* **Repository-Probleme** — jede `WARN`/`ERROR`-Zeile unter `## Repository problems` ist ein Befund und wird wörtlich zitiert.
* **Die Manager-Inventur** — `pep621` muss aus allen fünf gelockten PEP-621-Bäumen lesen (Backend + vier Service-Images), `pip-compile` darf gar nicht auftauchen, und **kein zweiter Manager** (`poetry`, `pip_requirements`, `pip-compile`) darf eine Datei innerhalb eines dieser fünf Bäume lesen.

    !!! note "Warum die Regel nicht „`poetry` darf nicht auftauchen" lautet"
        Gemessen mit `task renovate:dry-run` (Renovate 44.94.1, 16.09.2026): `enabled: false` schaltet die **Abhängigkeiten** eines Managers ab, nicht seine **Extraktion**. `poetry` liest weiterhin die zwei gelockten-losen Bibliotheken unter `src/libs/`. Eine Regel „`poetry` darf nicht auftauchen" hätte also jeden Tag auf einem korrekten Repository Alarm geschlagen.
* **Das Lock neben jeder Paketdatei** — das Dashboard listet *keine* Lockdateien, deshalb wird diese eine Tatsache aus dem Checkout gelesen. Der Bericht sagt das ausdrücklich.

Bei einem Befund öffnet bzw. aktualisiert der Lauf **ein einziges, dedupliziertes Issue** (Label `renovate-health`) statt nur rot zu werden — ein roter Zeitplan-Lauf ist nach einer Woche roter Zeitplan-Läufe unsichtbar. Umgekehrt gilt: Kann der Lauf *nicht entscheiden* (Issue unerreichbar, Body leer, Dashboard unparsbar), wird **der Lauf rot und es entsteht kein Issue** — ein unbestimmtes Ergebnis darf nicht wie ein sauberes aussehen (NFR-018 §2).

Die Erwartung selbst steht in `scripts/ci/check_renovate_dashboard.py` (`EXPECTED_PEP621_FILES`, `KNOWN_LOCKLESS_PEP621_FILES`); ein neuer Python-Baum wird dort eingetragen, statt die Regel stillschweigend aufzuweichen.

### Verwaiste Image-Koordinaten (Job `stale-image-upstreams`)

Renovate beantwortet die Frage „gibt es in **diesem** Repository einen neueren Tag?". Die Frage „bekommt dieses Repository überhaupt noch Tags?" stellt es nicht.

Genau daran lag es im Herbst 2026: Das Frontend-Image baute auf `nginxinc/nginx-unprivileged` auf. Upstream veröffentlicht seit dem 19.10.2026 nur noch unter `nginx/nginx-unprivileged`. Das alte Repository löste weiter auf, bekam aber keinen Tag mehr — der Pin sah einen Monat lang aktuell aus, und zehn Sicherheitskorrekturen kamen nie als Pull Request an.

Der zweite Job in `renovate-health.yml` fragt deshalb täglich für jedes Fremd-Image nach, wann sein Repository zuletzt Aktivität hatte:

* **Die Inventur wird aus dem Checkout gelesen**, nicht aus einer Liste: jede Referenz der Form `name:tag@sha256:…` in Dockerfiles, Compose-Dateien, Workflows, `.pins/` und Taskfiles sowie jeder Image-Block in den Helm-Values (ein `repository:` mit `tag:` oder `digest:` im selben Block oder unter einem `image:`-Schlüssel). Eigene Images (`kamerplanter-*`) zählen nicht. Das Protokoll des Laufs nennt jedes betrachtete Image einzeln.
* **Docker Hub** liefert das Datum des jüngsten Tag-Pushs. **ghcr.io** kennt kein Push-Datum; dort liest der Job das Build-Datum der jüngsten Tags. Der Bericht sagt je Image, welches der beiden Signale er gelesen hat.
* **Das Fenster beträgt 45 Tage.** Für Images, die selten erscheinen, steht ein größeres Fenster mit Begründung in `THRESHOLD_OVERRIDES_DAYS` in `scripts/ci/check_stale_image_upstreams.py` (derzeit `curlimages/curl`, `busybox`, `ghcr.io/hadolint/hadolint`).

!!! note "Was das Fenster leistet — und was nicht"
    Gemessen am 20.11.2026 lag die jüngste Aktivität bei 14 der 17 Images höchstens 15 Tage zurück; der größte Abstand zwischen zwei Push-Tagen eines Images im Standardfenster betrug 36 Tage. Ein Fenster von 30 Tagen hätte also auf einem gesunden Repository Alarm geschlagen.

    Die Kehrseite: Am Tag, an dem der nginx-Fall auf anderem Weg auffiel (Tag 31), hätte der Job noch geschwiegen. Er hätte am 03.12.2026 gemeldet. Die Prüfung begrenzt die Dauer der Stille, sie erkennt einen Umzug nicht am ersten Tag.

Ein Befund landet wie beim Dashboard-Job in **einem einzigen, deduplizierten Issue** (Label `stale-image-upstream`), das der Job aktualisiert und wieder schließt. Als Befund gilt auch ein Repository, das die Registry nicht mehr kennt (sie beantwortet schon die Frage nach der Tag-Liste mit „nicht vorhanden“), und ein Image auf einer Registry, die der Job nicht lesen kann — ein solches Image wird gemeldet und nicht stillschweigend durchgewunken.

Kann der Job *nicht entscheiden* — eine Registry ist nicht erreichbar oder drosselt, die Inventur ist leer, ein Pin ist nicht lesbar —, wird **der Lauf rot und es entsteht kein Issue**. Alle Abfragen an die Registries laufen anonym: Das Skript und seine Anfragen erhalten kein Token. Das `GITHUB_TOKEN` des Jobs (`issues: write`) nutzt nur der anschließende Issue-Schritt.

Wenn das Issue aufgeht: Sieh beim Upstream-Projekt nach, ob es umgezogen ist. Falls ja, ändere den Image-Namen an allen genannten Stellen und in `renovate.json5` im selben Pull Request. Erscheint das Projekt nur selten, trag ein größeres Fenster mit der gemessenen Kadenz als Begründung ein.

### `task renovate:dry-run` — die Konfiguration vor dem Merge beweisen

`renovate.json5` ist die eine Konfigurationsdatei im Repository, die **vor** dem Merge nichts prüft: eine Regel, die nichts trifft, ein versehentlich abgeschalteter Manager, ein Tippfehler in `managerFilePatterns` — all das parst sauber und fällt erst beim nächsten Renovate-Lauf auf, Stunden später und auf `develop`. Genau so wurde der `pip-compile`-Manager sechs Wochen lang stumm.

```bash
task renovate:dry-run                      # Manager-Inventur + vorgeschlagene Updates
LOG_LEVEL=debug task renovate:dry-run      # zusätzlich jede extrahierte Datei einzeln
```

Der Befehl fährt die gepinnte `renovate/renovate`-CLI in Docker mit `--platform=local --dry-run=full` gegen **diesen Arbeitsbaum** — inklusive nicht committeter Änderungen, was der Zweck ist. `src/backend/.venv`, `src/frontend/node_modules` und `node_modules` werden per **Mount-Maskierung** ausgeblendet, nicht per `ignorePaths`-Override: ein Override würde eine *andere* Konfiguration beweisen als die, die in Produktion läuft.

Ist `GITHUB_TOKEN` gesetzt, wird es durchgereicht; ohne Token laufen die Datasource-Abfragen anonym und stoßen schnell ans Rate-Limit — die Manager-Inventur stimmt dann trotzdem, die Update-Vorschläge nicht.

Gemessen am 16.09.2026 (Renovate 44.94.1) auf diesem Stand:

| Manager | Dateien | Bemerkung |
|---|---|---|
| `pep621` | 5 | Backend + vier Service-Images, jeweils mit `uv.lock` als `lockFiles` |
| `poetry` | 2 | `src/libs/kp_errortracking`, `src/libs/kp_vectordb` — Bibliotheken ohne Lock; Abhängigkeiten repository-weit deaktiviert |
| `pip_requirements` | 2 | nur `docs/` und `tools/rag-eval/` |
| `pip-compile` | — | taucht nicht mehr auf |

Das ist die Messung, gegen die `renovate-health.yml` die Dashboard-Inventur hält.

---

## Frontend-CI (`frontend.yml`)

Der Frontend-CI-Workflow läuft bei jedem Push auf `develop` und bei Pull Requests, sofern Dateien unter `src/frontend/` geändert wurden.

### Was geprüft wird

1. **TypeScript-Prüfung** — strikter Typen-Check ohne Ausgabe (`tsc --noEmit`)
2. **ESLint** — Qualitätsprüfung des TypeScript/React-Codes
3. **Vitest** — alle Unit- und Komponenten-Tests
4. **Vite-Build** — stellt sicher, dass der Produktions-Build fehlerfrei kompiliert

```yaml title=".github/workflows/frontend.yml (vereinfacht)"
jobs:
  lint-test-build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/setup-node@v4
        with:
          node-version: 25    # (1)!
          cache: npm
          cache-dependency-path: src/frontend/package-lock.json

      - run: npm ci
      - run: npx tsc --noEmit
      - run: npm run lint
      - run: npm run test
      - run: npm run build
```

1. Alle Frontend-Jobs laufen auf Node 26, wie die lokale Entwicklung. Der Check heißt aus historischen Gründen weiter `lint-test-build (22)`, weil er der required Context in `.github/settings.yml` ist. Das Frontend-Dockerfile baut ebenfalls mit `node:26-alpine` (siehe [Frontend-Image](#frontend-image) unten).

!!! tip "Lokale Prüfung vor dem Push"
    ```bash
    cd src/frontend
    npx tsc --noEmit
    npm run lint
    npm run test
    npm run build
    ```

### Build-Artefakt

Bei einem Push auf `develop` (nicht bei PRs) wird das fertige `dist/`-Verzeichnis als GitHub Actions Artefakt hochgeladen und für 7 Tage aufbewahrt. Das ermöglicht eine schnelle Inspektion des Build-Ergebnisses ohne lokales Kompilieren.

### Performance-Budgets & CI-Gates (`lighthouse`)

Zusätzlich zu `lint-test-build` läuft im selben Workflow ein eigenständiger Job, `lighthouse` (Check-Name `Bundle budget and Lighthouse CI`), der die Frontend-Ladeperformance überwacht (interne Referenz: UI-NFR-003). Er baut das Frontend einmal und führt über diesem Build zwei Gates aus. Der Job ist kein Pflicht-Check — ein Verstoß fällt sichtbar auf, blockiert aber nicht den Automerge. Lighthouse läuft auch dann, wenn das Bundle-Budget gebrochen ist, sodass beide Ergebnisse im selben Lauf vorliegen.

**Bundle-Budget — hartes Gate.** Nach dem Build prüft der Job mit `npm run bundle:check` (Skript `scripts/check-bundle-budget.mjs`) das initiale JavaScript- und CSS-Bundle sowie den dedizierten `/dashboard`-Route-Chunk gegen die Budgets in `bundle-budget.json`:

| Prüfung | Budget (gzip) | Gemessener IST-Wert |
|---|---|---|
| Initiales JavaScript-Bundle | 490 KB | ~471,8 KB |
| Initiales CSS-Bundle | 50 KB | unter Budget |
| `/dashboard`-Route-Chunk | 12 KB | unter Budget |

Der Job läuft nur bei Pull Requests, die das Frontend ändern (dieselbe Erkennung wie `lint-test-build`), sowie bei jedem Push auf `develop`. Eine Überschreitung lässt den Job fehlschlagen; der Bundle-Analyzer-Report (Treemap via `rollup-plugin-visualizer`) wird als Artefakt `bundle-stats` hochgeladen. Möglich wird dieses Budget durch eine `manualChunks`-Vendor-Strategie in `vite.config.ts`: React, MUI-Core, Redux Toolkit und react-i18next werden eager in stabile, langlebige Vendor-Chunks gruppiert, während schwere routen-gebundene Bibliotheken (`recharts`, `@mui/x-*`, `react-grid-layout`) lazy bleiben.

!!! note "300-KB-Ziel noch nicht erreicht"
    UI-NFR-003 formuliert für das initiale JavaScript-Bundle einen Zielwert von 300 KB gzip. Das aktuelle Budget von 490 KB sichert lediglich den gemessenen Ist-Stand gegen unbemerktes weiteres Wachstum ab, erreicht das Ziel aber noch nicht. Haupttreiber ist das eager geladene i18n-Übersetzungsbundle (~160 KB gzip). Das Erreichen des 300-KB-Ziels erfordert Lazy-Loading der Übersetzungen und ist als offener Folgeschritt vorgesehen. <!-- UI-NFR-003 R-013 -->

!!! tip "Lokale Prüfung vor dem Push"
    ```bash
    cd src/frontend
    npm run build
    npm run bundle:check
    ```

**Lighthouse — überwiegend Report-only.** Danach führt der Job `npm run lhci` (Lighthouse CI, mobile Emulation mit gedrosseltem 4G-Netzwerk) gegen den gebauten `dist/`-Ordner aus und prüft die Core-Web-Vitals-Schwellenwerte aus UI-NFR-003 (First Contentful Paint < 1,5 s, Largest Contentful Paint < 2,5 s, Time to Interactive < 3,5 s, Cumulative Layout Shift < 0,1, Total Blocking Time < 200 ms) sowie den Performance-Score (≥ 0,9) und den Accessibility-Score. Die Performance-Assertions in `lighthouserc.json` stehen auf `warn`-Stufe und machen Regressionen nur im Report sichtbar. Der Accessibility-Score steht auf `error`-Stufe mit einer Untergrenze von 0,98: Fällt er darunter, wird der Job rot. Der vollständige Bericht wird als Artefakt `lighthouse-report` hochgeladen.

---

## Container-Build und -Publikation (`docker-publish.yml`)

Dieser Workflow baut und publiziert alle Container-Images sowie den Helm-Chart. Er wird ausgelöst durch:

- Push auf `develop` (wenn Backend-, Frontend- oder Helm-Dateien geändert wurden)
- Push eines `v*`-Tags (Release) — dann werden alle Komponenten gebaut, unabhängig von Pfadänderungen
- Manuell über `workflow_dispatch`

### Pfad-basiertes Filtern

Damit nicht bei jeder Änderung alle Images neu gebaut werden, ermittelt ein `changes`-Job zuerst, welche Komponenten betroffen sind:

```
src/backend/**  →  build-backend
src/frontend/** →  build-frontend
helm/**         →  publish-helm-charts
```

Bei einem `v*`-Tag oder manuellem Auslösen wird das Filtern übersprungen — es werden immer alle Komponenten gebaut.

!!! info "Woran ein Filter gemessen wird"
    Jeder Pfadfilter — ob an `on:` eines Workflows oder als `dorny/paths-filter`-Schritt — wird nicht an dem geprüft, was der Workflow-Text *erwähnt*, sondern an dem, was der Job tatsächlich *liest*. `scripts/ci/lane_inputs.py` zeichnet die Lesemenge eines Jobs unter `strace` auf (Subprozesse eingeschlossen) und legt sie als Manifest unter `.github/lane-inputs/` ab; der Guard `test_lane_filters_cover_measured_inputs.py` hält jeden Filter dagegen und wird rot, wenn ein gefilterter Job kein Manifest hat, das Manifest älter ist als der Job oder ein gelesener Pfad außerhalb des Filters liegt. Die Regel steht in NFR-018 §4.3. Diese Prüfungen brauchen eine frische Messung, sobald sich ein Job ändert. Deshalb laufen sie nur im wöchentlichen Lauf von `lane-inputs.yml` auf `develop` und in keinem Pull-Request-Check; eine Abweichung behebt dort ein Bot-Pull-Request ([Details](#lane-inputs)).

### Backend-Image

Das Backend-Image basiert auf `python:3.15-slim` und nutzt ein Multi-Stage-Dockerfile mit einer gemeinsamen `base`-Stage sowie getrennten `dev`- und `prod`-Zielen (`docker build .` ohne `--target` baut standardmäßig `prod`, da es die letzte Stage ist). Die `dev`-Stage läuft als root für Skaffold-Hot-Reload; die `prod`-Stage läuft als nicht-root Nutzer (UID 1000):

```dockerfile title="src/backend/Dockerfile (vereinfacht, prod-Stage)"
FROM python:3.15-slim AS base
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.12.12 /uv /bin/uv
ENV UV_PYTHON=/usr/local/bin/python3 UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"
COPY pyproject.toml uv.lock ./

FROM base AS prod
RUN uv sync --locked --no-install-project
COPY . .
RUN groupadd -g 1000 app && useradd -u 1000 -g 1000 -d /app -s /usr/sbin/nologin app \
    && chown -R 1000:1000 /app
USER 1000
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Das Image wird nach `ghcr.io/nolte/kamerplanter-backend` gepusht. Abhängigkeiten kommen ausschließlich aus dem Hash-tragenden `uv.lock` (interne Referenz: NFR-009): `uv sync --locked` verweigert ein Lock, das `pyproject.toml` nicht mehr erfüllt, und verifiziert jedes Artefakt gegen seinen Hash — die Abhängigkeiten liegen als eigene, cachebare Schicht unter `/opt/venv`, die Anwendung wird aus `/app` importiert.

### Frontend-Image {#frontend-image}

Das Frontend-Image verwendet ebenfalls ein Multi-Stage-Dockerfile: Zuerst wird die React-App mit Node.js 24 gebaut, dann werden die statischen Dateien in ein schlankes, **unprivilegiertes** nginx-Image kopiert (läuft nicht als root, kompatibel mit `runAsNonRoot`):

```dockerfile title="src/frontend/Dockerfile (vereinfacht)"
FROM node:26-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx/nginx-unprivileged:1.31-alpine AS prod
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 8080
```

Das Image wird nach `ghcr.io/nolte/kamerplanter-frontend` gepusht. Der interne Port ist `8080` (unprivilegiertes nginx darf nicht an Port 80 binden), gemappt auf den öffentlichen Port 8080 in Docker Compose bzw. Port 80 im Helm-Chart-Service.

### Image-Tags

Docker-Metadata wird automatisch per `docker/metadata-action` erzeugt:

| Tag-Schema | Beispiel | Wann |
|-----------|---------|------|
| `latest` | `kamerplanter-backend:latest` | Push auf `develop` |
| Commit-SHA | `kamerplanter-backend:a3f7c2b` | Immer |
| Branch-Name | `kamerplanter-backend:develop` | Push auf Branch |
| Semantic Version | `kamerplanter-backend:1.2.0` | `v1.2.0`-Tag |
| Major.Minor | `kamerplanter-backend:1.2` | `v1.2.0`-Tag |

!!! warning "`latest` ist eine bewegliche Referenz"

    `latest` wird bei jedem Push auf `develop` überschrieben und zeigt danach auf
    andere Bytes. Für alles, was reproduzierbar sein muss — Deployments,
    Rollbacks, Fehleranalyse — brauchst du eine Referenz, die stehen bleibt. Das
    Helm-Chart benutzt deshalb seit #987 keinen beweglichen Tag mehr, sondern
    einen unveränderlichen Digest: [Deployment und Rollback](#deployment-und-rollback).

    Wie teuer das ohne Digest ist, ist gemessen und nicht behauptet: mit
    `pullPolicy: IfNotPresent` — genau der Wert, den das Chart setzt — liefert
    ein Node nach `rollout restart` **weiter das alte Image**, obwohl die
    Registry unter demselben Tag längst andere Bytes ausliefert. Kubernetes
    erzwingt `Always` für ein `:latest` nur, solange `imagePullPolicy` *nicht*
    gesetzt ist; ein explizit gesetztes `IfNotPresent` gewinnt. So hat der
    `inference-service` wochenlang ein Image ohne die `/pest/*`-Routen bedient.

### Was jedes Artefakt absichert

Jede Artefaktklasse, die dieses Projekt ausliefert, braucht eine benannte Stage,
die sie absichert — sonst wird eine Lücke erst dann sichtbar, wenn sie ausgenutzt
wird. Die folgende Matrix ist die Antwort auf die Frage „was garantiert
eigentlich wer?" und wird beim Ändern der Pipeline mitgepflegt.

| Artefaktklasse | Sichernde Stage | Garantien |
|---|---|---|
| Container-Images (8 Stück) | `build-*` in `docker-publish.yml` | aus der Quelle gebaut, Integrität (Digest), Provenance (signiert) |
| Helm-Chart (OCI) | `publish-helm-charts` | aus der Quelle gebaut, Integrität (Digest), Provenance (signiert) |
| `openapi.json` (Release-Asset) | `openapi-asset` in `release-publish.yml` | aus der Quelle gebaut, Anhang wird nach dem Upload verifiziert |
| `docker-compose-<version>.yml`, `.env.example-<version>` | `update-release-assets` | aus der Quelle gebaut |
| Python-Abhängigkeiten | `pip-audit`, `pip-licenses`, `lock-staleness` in `backend.yml` | Policy geprüft (CVE, Lizenz, Lock-Integrität) |

**Bekannte Lücken** — bewusst offen, nicht übersehen:

- Die drei Release-Assets tragen **keine** Provenance. Für die von GitHub
  gehosteten Release-Dateien gibt es keinen Verifikationspfad, der dem
  Registry-Attest entspricht.
- Für JavaScript-Abhängigkeiten gibt es noch keine eigene Policy-Stage; Trivy
  deckt sie nur auf Stufe `CRITICAL` ab.

#### Provenance prüfen

Images und Chart tragen von der Plattform erzeugte und signierte Build-Provenance
(`actions/attest-build-provenance`). Vor einem Deployment prüfbar mit:

```bash
gh attestation verify \
  oci://ghcr.io/nolte/kamerplanter-backend:1.2.0 \
  --repo nolte/kamerplanter
```

Was das aussagt und was nicht: Provenance belegt die **Herkunft** — welcher
Commit, welcher Workflow-Lauf, welche gepinnten Eingaben. Sie ist **keine**
Aussage darüber, dass ein Artefakt sicher ist. Sicherheitsbefunde bleiben Sache
der Supply-Chain-Stages.

### Helm-Chart

Das Helm-Chart für Kamerplanter liegt unter `helm/kamerplanter/` und wird als OCI-Artefakt gepusht:

```
oci://ghcr.io/nolte/charts/kamerplanter
```

Bei einem Release-Tag werden `version` und `appVersion` in `Chart.yaml` automatisch auf die Release-Version gesetzt, bevor das Chart gepackt wird. Auf jedem anderen Ref greift dieser Rewrite **nicht** — dort wird die Version gepackt, die im Baum steht, und `develop` hat dafür einen eigenen Kanal (siehe [Zwei Kanäle](#zwei-kanaele)). Gleichzeitig pinnt `scripts/ci/pin_chart_image_digests.sh` jedes Kamerplanter-Image in `values.yaml` auf `<version>@sha256:<digest>` — adressiert über den YAML-Pfad, nicht über eine Textersetzung des Literals `tag: latest`. Derselbe Lauf liest die Datei anschließend erneut und bricht das Release ab, falls ein Kamerplanter-Image die Umstellung überlebt hat.

Der Digest wird dabei aus der Registry aufgelöst, nicht aus den Build-Jobs durchgereicht. Das prüft nebenbei, dass `<image>:<version>` überhaupt existiert — deshalb hängt `publish-helm-charts` seit #987 per `needs:` hinter den Image-Builds. Und es ist der Unterschied zwischen „unveränderlich" und „unveränderlich per Konvention": ein Versions-Tag lässt sich neu pushen, ein Digest nicht.

!!! info "Warum nicht nur die Version?"

    Bis #987 pinnte dieser Schritt den nackten Versions-Tag. Das war besser als
    das `:latest` im develop-Stand, aber ein Tag bleibt eine Referenz auf einen
    Namen: wird der Publish-Workflow für ein bestehendes Tag erneut ausgeführt,
    zeigt derselbe Name auf andere Bytes, und kein Konsument kann das bemerken.

#### Zwei Kanäle: `develop` und Release {#zwei-kanaele}

Unter derselben OCI-Adresse liegen zwei Sorten von Tags, und sie bedeuten
Verschiedenes:

| Kanal | Version im Baum | Veröffentlichter OCI-Tag | Lebensdauer |
|-------|-----------------|--------------------------|-------------|
| `develop` | eine Vorabversion mit dem Zusatz `-dev`, derzeit `0.2.1-dev` | `charts/kamerplanter:0.2.1-dev` | wird bei **jedem** `helm/`-Merge überschrieben |
| Release | reine Version, vom Tag gesetzt | `charts/kamerplanter:0.1.0` | gehört genau einem Release und wird nicht neu gepusht — mit einer gemessenen Ausnahme, siehe unten |

<!-- Quelle: helm/kamerplanter/Chart.yaml, scripts/check_chart_develop_version.py, scripts/ci/determine_chart_version.sh -->

Zwei Dinge, die die Tabelle nicht sagt und die man leicht falsch liest:

- **Am `-dev`-Wert ist nur der Bezeichner `dev` erzwungen, nicht die Nummer
  davor.** `0.2.1-dev` benennt das beabsichtigte nächste Release, ist aber keine
  Zusage: Sobald `v0.2.1` erscheint, sortiert `0.2.1-dev` *unter* dem Release,
  und kein Turnus hebt den Wert an. Nötig ist das auch nicht — die Kollision
  bleibt bei jeder `-dev`-Nummer unmöglich, und genau das ist der Grund, warum
  die Prüfung nichts Stärkeres verlangt.
- **Der Beispiel-Tag in der Release-Zeile ist `0.1.0` und nicht `0.2.0`.**
  `0.1.0` trägt im Manifest noch den Zeitstempel seines Releases (`created`
  06.08.2026 um 13:38:04 UTC, 15 Sekunden nach der Veröffentlichung von
  `v0.1.0`), `0.2.0` dagegen den eines `develop`-Builds. `0.2.0` ist damit der
  eine Release-Tag, für den die Spalte „Lebensdauer" nicht gilt — der Vorfall
  weiter unten, unrepariert und deshalb kein Beispiel für die Regel.
  <!-- #1222 -->

Die beiden Kanäle sind **disjunkt**, und das wird an beiden Enden erzwungen —
nicht als Konvention, sondern als Prüfung:

- `scripts/check_chart_develop_version.py` läuft als Hook im Pflicht-Check
  `static` und weist jede Chart-Version im Baum zurück, deren erster
  Vorab-Bezeichner nicht exakt `dev` lautet. Der `develop`-Baum kann damit keine
  Version tragen, die ein Release je publizieren würde.
- `scripts/ci/determine_chart_version.sh` weist umgekehrt ein Release-Tag ab,
  das den Vorab-Bezeichner `dev` trägt, und zwar bevor gepackt und gepusht wird.
  `v0.3.0-dev` ist deshalb kein gültiges Release-Tag. `v0.3.0-rc1` und
  `v0.3.0-beta.1` bleiben erlaubt — sie können mit dem `develop`-Kanal nicht
  kollidieren.

!!! danger "Kein Deployment zeigt auf den `-dev`-Kanal"

    Der `-dev`-Tag wird bei jedem `helm/`-Merge nach `develop` mit anderen Bytes
    überschrieben. Das ist sein Zweck, kein Defekt. Ein `targetRevision`, ein
    `--version` oder ein `image.tag`, der darauf zeigt, ist deshalb kein fester
    Stand: Der ausgerollte Inhalt ändert sich, ohne dass sich im
    GitOps-Repository irgendetwas ändert — und niemand sieht einen Diff.
    Verankere ausschließlich eine reine Release-Version oder den
    Manifest-Digest.

    Warum es diese Trennung gibt, gemessen: Bis zum 18.08.2026 trug der
    `develop`-Baum die Version `0.2.0` — die Version eines *veröffentlichten*
    Releases. Der Chart-Tag `charts/kamerplanter:0.2.0` wurde am 13.08.2026 mit
    dem Release `v0.2.0` publiziert und fünf Tage später aus `develop` erneut
    überschrieben, mit anderem Inhalt unter derselben Versionsreferenz. Ein
    Konsument konnte das nicht bemerken; sichtbar wurde es erst beim Vergleich
    des Zeitstempels `org.opencontainers.image.created` am OCI-Manifest mit dem
    Veröffentlichungsdatum des Releases.
    <!-- #1222 -->

```bash
# Chart direkt verwenden — immer eine veröffentlichte Version, nie eine -dev
helm pull oci://ghcr.io/nolte/charts/kamerplanter --version 1.2.0
```

### Layer-Caching

Die Image-Builds vor dem Merge (`docker-lint-build.yml`) und der E2E-Stack nutzen den GitHub Actions Cache (`type=gha`) für Docker-Layer. Das beschleunigt Folge-Builds erheblich, wenn sich nur wenige Schichten ändern.

Die veröffentlichten Images (`docker-publish.yml`) und die eigenen Jobs des Release-Laufs (`release-publish.yml`) nutzen **keinen** Actions Cache, sie bauen kalt. Der Grund: Ein Cache-Eintrag im Scope von `develop` kann von jedem Code geschrieben werden, der in einem Lauf auf `develop` läuft, und jede Ref liest diesen Scope. Ein veröffentlichtes Image soll nicht aus Schichten entstehen, die so ein Code hinterlegt haben könnte. Der Guard `scripts/check_untrusted_checkout_permissions.py` lehnt deshalb einen Cache in jedem Job ab, der etwas veröffentlichen darf (Schreibrecht auf `contents`, `packages`, `attestations`, `id-token`, `deployments` oder `pages`). Wiederverwendbare Workflows (`uses:` auf Job-Ebene, etwa der Veröffentlichungsjob des Releases) kann der Guard nicht lesen; ob sie einen Cache wiederherstellen, ist nicht geprüft.

Jede Image-Build-Definition in `docker-lint-build.yml` bekommt einen **eigenen BuildKit-Cache-Scope** (`scope=<name>`, lesend wie schreibend gleich). Ein Build mit derselben Definition wie ein E2E-Service (gleicher Kontext, gleiches Dockerfile, kein `target:`) nutzt dessen Scope: `e2e-backend` für das Backend, `e2e-frontend` für das Frontend. Der Guard `test_docker_build_cache_scopes.py` erzwingt das im Pflicht-Check `Write-route and tree guards`.

Der Grund: Ohne `scope=` schreiben alle Jobs in den gha-Standard-Scope `buildkit`, und jeder Export ersetzt den Index des vorigen – die Jobs überschreiben sich gegenseitig den Cache. Zusätzlich sind Caches von Pull Requests nur für den eigenen Ref lesbar. Der E2E-Stack schreibt seine Scopes auch auf `develop`; teilt ein Build den Scope, profitiert er von diesen Einträgen. Ein falscher Scope kostet höchstens einen Cache-Miss, nie ein falsches Image.

---

## Skaffold-Verify (`skaffold-verify.yml`)

Dieser Workflow läuft bei Pull Requests auf `develop`, wenn `skaffold.yaml`, Helm-Dateien oder Dockerfiles geändert wurden. Er stellt sicher, dass die lokale Entwicklungsumgebung weiterhin funktionsfähig ist.

### Was geprüft wird

1. **`helm dependency build`** — lädt die Chart-Abhängigkeiten herunter (bjw-s common chart, valkey)
2. **`helm lint`** — prüft das Helm-Chart auf Syntaxfehler mit den Dev-Values
3. **`helm template`** — rendert alle Kubernetes-Manifeste und prüft die Templating-Logik
4. **`skaffold diagnose`** — validiert die Skaffold-Konfiguration
5. **`skaffold render`** — erzeugt gerenderte Manifeste und lädt sie als Artefakt hoch

Der Workflow baut keine Images: Er installiert nur das `skaffold`-Binary und prüft, ob Konfiguration und Chart zusammenpassen. Ob die `dev`-Stages der Dockerfiles bauen, zeigt sich beim ersten `skaffold dev` auf deinem Rechner.

!!! note "Skaffold ist nur für die lokale Entwicklung"
    Skaffold wird ausschließlich für die lokale Entwicklungsumgebung (Kind-Cluster) verwendet. Produktions-Deployments laufen nicht über Skaffold, sondern über den `docker-publish`-Workflow in Kombination mit dem Helm-Chart.

---

## Gemessene Eingaben der Pfadfilter (`lane-inputs.yml`) {#lane-inputs}

Viele Workflows laufen nur, wenn ein Pull Request bestimmte Pfade ändert. Ein solcher Pfadfilter ist eine Behauptung: „Eine Änderung außerhalb dieser Pfade kann das Ergebnis des Jobs nicht ändern.“ Ob das stimmt, hängt davon ab, welche Dateien der Job tatsächlich **liest** — nicht davon, welche Pfade im Workflow erwähnt werden.

Deshalb gibt es unter `.github/lane-inputs/` pro gefiltertem Job ein Manifest mit seiner gemessenen Lesemenge. Der Guard `src/backend/tests/unit/guards/test_lane_filters_cover_measured_inputs.py` hält jeden Pfadfilter gegen diese Menge: Liest ein Job eine Datei, die sein Filter nicht auswählt, schlägt der Guard an. Dann wird der **Filter** erweitert. Nur wenn eine Datei für das Ergebnis des Jobs wirklich keine Rolle spielt oder ein anderer, ungefilterter Pflicht-Job sie ohnehin prüft, steht sie mit konkreter Begründung unter `accepted_gaps` (mit `covered_by`, wenn ein anderer Job einspringt — der Guard prüft dann, dass dieser Job die Datei laut seinem eigenen Manifest auch liest).

### Was der Workflow tut

Der Workflow `lane-inputs.yml` misst die Lesemengen dort, wo die Jobs selbst laufen — auf einem GitHub-Runner:

1. **plan** liest alle Manifeste und erzeugt pro Manifest einen Matrix-Eintrag. Eine zweite Liste der Jobs gibt es nicht.
2. **record** führt die im Manifest festgehaltenen Befehle unter `strace` erneut aus und schreibt ein frisches Manifest. Die Umgebung des echten Jobs wird aus dessen Workflow abgeleitet (zum Beispiel ein per `$GITHUB_PATH` eingehängtes `.venv/bin`). Fehlt ein Werkzeug oder schlägt ein Befehl fehl, wird kein kürzeres Manifest geschrieben, sondern der Eintrag schlägt fehl.
3. **compare** vergleicht die eingecheckten Manifeste mit der Messung (Lesemenge, Job-Hash, Status, Befehle) und schlägt bei jeder Abweichung an.
4. **guard** lässt die Regeln des Guards laufen, die eingecheckte Manifeste gegen die aktuellen Workflows halten — einmal gegen den Stand auf `develop` und einmal mit der frischen Messung darübergelegt.
5. **propose** öffnet bei einer Abweichung einen Bot-Pull-Request auf dem Branch `bot/lane-inputs-refresh`, der genau die Messung enthält. Ist der Guard mit der Messung grün, trägt er das Label `automerge` und wird gemergt, sobald die Pflicht-Checks grün sind. Gibt es keine Abweichung, öffnet er nichts und schließt einen noch offenen Bot-Pull-Request.

Er läuft wöchentlich auf `develop` und auf Abruf, **nicht** bei Pull Requests. Ein Pull Request, der einen Workflow-Job oder die Eingaben eines gefilterten Jobs ändert, braucht also keine Messung: Die Regeln, die dafür eine Messung bräuchten, laufen in keinem Pull-Request-Check. Die Abweichung zeigt der nächste Lauf auf `develop`, und der Bot-Pull-Request behebt sie. Der Workflow und die Regeln, die eine Messung brauchen, sind **nicht verpflichtend** (advisory): Sie zeigen fast jede Woche eine Abweichung. Die Regeln des Guards, die ohne Messung auskommen, laufen seit 2026-11-22 im Pflicht-Check `Write-route and tree guards` — hochgestuft anhand ihrer gemessenen Historie (NFR-018 §4.3, #1683).

!!! note "Warum der wöchentliche Lauf auch ohne eigenen Fehler rot werden kann"
    Viele Jobs listen Verzeichnisse auf. Kommt dort eine Datei hinzu, wächst ihre Lesemenge — das eingecheckte Manifest ist dann veraltet, obwohl niemand etwas falsch gemacht hat. Genau das soll der wöchentliche Lauf sichtbar machen; der Bot-Pull-Request bringt die Manifeste danach wieder auf den gemessenen Stand.

### Wenn der Bot-Pull-Request nicht automatisch gemergt wird

`reads:` wird nie von Hand bearbeitet. Trägt der Bot-Pull-Request kein `automerge`, reicht die Messung allein nicht: Der Job liest einen Pfad, den sein Filter nicht auswählt. Dann erweiterst du auf dem Bot-Branch den Pfadfilter im Workflow — oder begründest die Lücke unter `accepted_gaps`. Der Body des Bot-Pull-Requests nennt die Pfade. Ändert sich dabei die Job-Definition (nicht nur die Filtermuster, die im Job-Hash nicht enthalten sind), stößt du danach einen neuen Lauf an:

```bash
gh workflow run lane-inputs.yml --ref develop
```

Den Guard mit diesen Regeln startest du lokal so (aus `src/backend`):

```bash
python -m pytest -q tests/unit/guards/test_lane_filters_cover_measured_inputs.py tests/unit/test_lane_inputs_recorder.py --lane-inputs-drift -m lane_inputs_drift
```

Ein Lauf auf einem anderen Branch als `develop` misst diesen Branch und meldet nur, was er vorschlagen würde; einen Pull Request öffnet er nicht.

---

## Capability-Reach-Audit (`reach-audit.yml`) {#reach-audit}

Die Reach-Audit fragt bei jeder deklarierten Fähigkeit, ob sie wirklich erreicht, was sie verspricht: Sie führt die freigegebenen Proben unter `project/reach-probes/` aus und stuft jede Fähigkeit als *reached*, *partially reached*, *not reached* oder *not probed* ein. Die **T2**-Proben brauchen den vollen Stack mit Seed-Daten (einen Docker-Compose-Stack und den Bau des Reranker-Images). Dieser Workflow führt sie auf einem GitHub-Runner aus, damit du den Stack nicht auf deinem Rechner starten musst.

Der Workflow ist **beratend**: Er läuft wöchentlich und auf Abruf, nie bei Pull Requests, und er ist kein Pflicht-Check.

### Starten

```bash
gh workflow run reach-audit.yml                       # T0, T1 und T2
gh workflow run reach-audit.yml -f include_t2=false   # nur T0 und T1
```

Ein kalter Lauf baut zwei Images (den Backend-Stack und den Reranker mit Modell-Download) und kann deutlich über eine Stunde dauern; ein warmer Lauf braucht rund 15 Minuten.

### Was das Ergebnis bedeutet

Der Job schreibt den Bericht `.audits/capability-reach/<Datum>.md` und lädt ihn als Artefakt `capability-reach-report` hoch; die Job-Zusammenfassung nennt, was Aufmerksamkeit braucht.

- **Der Job ist rot**, wenn eine Probe *not reached* gemessen hat, wenn eine Umgebung (Stack, Seed, Reranker) nicht hochkam, wenn eine Probe *weakened* oder ungültig ist oder wenn der Runner selbst scheiterte.
- **Der Job bleibt grün und nennt eine Warnung** bei einer *veralteten* Probe (ihre Deklaration hat sich nach der Ableitung geändert), bei einer Fähigkeit, für die sich keine Probe bauen ließ (*not constructible*), und bei *partially reached*. Das sind Abdeckungslücken, keine Defekte. Eine veraltete Probe bearbeitest du nicht von Hand: Du bestätigst sie neu oder leitest sie mit dem Skill `capability-reach-audit` neu ab.

Die Überschrift des Berichts zählt die Einträge, die **nicht geprüft** wurden. Lies diese Zahl zuerst: Sie sagt, wie viel der deklarierten Fläche die Audit nicht gemessen hat.

!!! note "Der Runner gehört nicht zu diesem Repository"
    `reach_audit.py` stammt aus `nolte/claude-shared` und wird im Workflow auf einem festen Commit ausgecheckt. Den Commit zu ändern ist eine bewusste Ein-Zeilen-Änderung in `reach-audit.yml`.

---

## Release-Prozess

Ein Release ist der Schritt, mit dem aus einem Stand auf `develop` eine ausgelieferte Version wird. Er läuft **nicht** automatisch an: Ein Mensch stößt ihn an, und alles danach ist automatisch.

!!! danger "Ein Entwurf ist keine Auslieferung"

    `release-drafter.yml` läuft bei **jedem** Push auf `develop` und hält einen
    Release-Entwurf aktuell. `release-publish.yml` läuft dagegen **nur** über
    `workflow_dispatch`. Das sichtbarste Release-Artefakt des Repositories ist
    deshalb dauerhaft ein *Entwurf* — er trägt eine Versionsnummer, listet die
    Änderungen und liest sich wie ein fertiges Release, hat aber kein Git-Tag,
    ist über die API nicht als Release abrufbar und liegt auf keinem
    Auslieferungspfad. Solange niemand ihn veröffentlicht, ist kein einziger
    Commit ausgeliefert.

    Genau diese Lage ist gemessen worden: Ein Entwurf `v0.2.1` existierte seit
    dem 13.08.2026; am 14.08. wurde eine Fehlerbehebung nach `develop` gemergt;
    am 16.08. lief in der Instanz weiterhin der Stand von davor. Das jüngste
    *veröffentlichte* Release war die ganze Zeit `v0.2.0`. Beobachtet wird das
    seitdem von [`release-lag.yml`](#pruefungen-auslieferungskette).

    War der Entwurf absichtlich zurückgehalten? Nein — das ist inzwischen
    aktenkundig beantwortet. Der von `release-lag.yml` erzeugte Alarm (#1229)
    feuerte am 19.08.2026; `v0.2.1` wurde noch am selben Tag veröffentlicht, und
    #1229 schloss sich am 20.08.2026 automatisch, weil die Prüfung danach
    wieder grün war. Das war ein **Versäumnis im Ablauf**, kein absichtliches
    Zurückhalten.
    <!-- #1210 -->

### Schritt 1: Release-Entwurf vorbereiten (automatisch)

Der `release-drafter`-Workflow aktualisiert bei jedem Push auf `develop` automatisch einen Release-Entwurf mit den Änderungen seit dem letzten Tag. Er schlägt dabei auch die nächste Versionsnummer vor.

### Schritt 2: Release veröffentlichen (manuell — der eine Handgriff)

Ein Maintainer startet `release-publish.yml` von Hand: **Actions → Release Publish → Run workflow**, mit dem Tag des offenen Entwurfs. Sinnvollerweise zuerst mit `dry_run: true` — das validiert, ohne den Entwurf umzustellen.

```bash
# Äquivalent über die CLI
gh workflow run release-publish.yml -f tag=v1.2.0 -f dry_run=true
gh workflow run release-publish.yml -f tag=v1.2.0
```

Das Veröffentlichen ist der Moment, in dem das Git-Tag überhaupt erst entsteht — ein Entwurf hat keins.

### Schritt 3: Was am veröffentlichten Release hängt (automatisch)

Das entstehende `v*`-Tag löst `docker-publish.yml` aus: Alle Images und der Helm-Chart werden mit der Release-Versionsnummer gebaut, und `scripts/ci/pin_chart_image_digests.sh` pinnt jedes Kamerplanter-Image in den Chart-Values auf `<version>@sha256:<digest>`.

Parallel starten am Ereignis „Release veröffentlicht" zwei weitere Workflows:

**`release-cd-deliver-docs.yml`** — deployt die MkDocs-Dokumentation auf GitHub Pages über einen wiederverwendbaren Workflow aus `nolte/gh-plumbing`.

**`release-cd-refresh-master.yml`** — aktualisiert den `main`-Branch auf den Stand des neuen Release-Tags. `main` zeigt damit immer auf den zuletzt veröffentlichten stabilen Stand.

### Schritt 4: Release-Assets (automatisch)

Der `update-release-assets`-Job im `docker-publish`-Workflow hängt am Release folgende Dateien an:

- `docker-compose-1.2.0.yml` — versionierte Docker-Compose-Datei für Self-Hosting
- `.env.example-1.2.0` — Vorlage für Umgebungsvariablen
- Container-Image-Referenzen und Helm-Pull-Befehl im Release-Text

### Zusammenfassung Release-Ablauf

<!-- diagram-source: measured against .github/workflows/release-publish.yml (workflow_dispatch only), release-drafter.yml, docker-publish.yml (tags: v*), release-cd-*.yml -->
```mermaid
sequenceDiagram
    participant Dev as Maintainer
    participant GH as GitHub
    participant GHCR as ghcr.io

    Note over GH: release-drafter hält laufend<br/>einen Entwurf aktuell
    Dev->>GH: run release-publish.yml (tag=v1.2.0) — manuell
    GH->>GH: draft = published, Git-Tag v1.2.0 entsteht
    GH->>GH: docker-publish.yml startet (Trigger: v*-Tag)
    GH->>GHCR: push backend image :1.2.0
    GH->>GHCR: push frontend image :1.2.0
    GH->>GHCR: push Helm chart :1.2.0 (Images auf Digest gepinnt)
    GH->>GH: attach release assets
    GH->>GH: deploy MkDocs docs
    GH->>GH: update main branch
```

---

## Deployment und Rollback

Ein Cluster erfährt **nicht** dadurch von einer neuen Version, dass ein Tag umgebogen wird. Das **veröffentlichte** Chart referenziert jedes Kamerplanter-Image über einen unveränderlichen Digest, den der Release-Job beim Packen einsetzt:

```yaml
image:
  repository: ghcr.io/nolte/kamerplanter-backend
  tag: 0.2.1@sha256:af9bec…    # (1)!
  pullPolicy: IfNotPresent      # (2)!
```

1. Entscheidend ist der Teil **nach** dem `@`. Der Digest ist inhaltsadressiert und kann sich nicht bewegen. Die Version davor ist keine bewegliche Referenz, sondern ein Etikett — aufgelöst wird sie von niemandem. Im Repository steht an dieser Stelle `tag: latest`: `scripts/ci/pin_chart_image_digests.sh` schreibt beim Release jede Kamerplanter-Referenz auf `<version>@sha256:<digest>` um, und `scripts/check_chart_image_digests.py` prüft im selben Job, dass keine entkommen ist. Der `develop`-Baum mit `latest` ist deshalb ausdrücklich kein Deploy-Kanal (siehe [Zwei Kanäle](#zwei-kanaele)).
2. Bleibt bewusst `IfNotPresent`. Ein Digest ist inhaltsadressiert: Ein Image, das auf dem Node liegt, **ist** das angeforderte — ein erneuter Pull könnte das nur bestätigen. `Always` würde jeden Pod-Start von der Erreichbarkeit der GHCR abhängig machen und nichts gewinnen. Mit einem beweglichen `latest` wäre derselbe Wert eine Falle — ein weiterer Grund, warum der Baum nicht ausgerollt wird.

### So kommt eine neue Version in die Produktion {#so-kommt-eine-neue-version-in-die-produktion}

Die Produktions-Instanz rollt **ausschließlich Release-Versionen** aus. Das ist eine Betriebsentscheidung und nicht bloß der zufällige Ist-Zustand: Die ArgoCD-`Application` verankert den Chart an einer veröffentlichten Chart-Version, nicht an einem Branch.

```mermaid
graph TD
    A[1. Merge nach develop] --> B[2. docker-publish<br/>Images nach GHCR, Tag latest]
    B -.Vorstufe, erreicht die Produktion nicht.-> C
    C[3. Maintainer veröffentlicht ein Release<br/>MANUELL] --> D[4. docker-publish pinnt<br/>Chart-Images auf Version + Digest]
    D --> E[5. targetRevision im GitOps-Repo<br/>auf die neue Chart-Version heben — MANUELL]
    E --> F[6. ArgoCD synct, Pods rollen]
```

Ausgeschrieben sind das sechs Sprünge, und jeder gehört einem anderen Akteur:

1. **Merge nach `develop`** — der Commit, der den Code ändert. Ein Mensch.
2. **`docker-publish.yml`** baut die Images und pusht sie nach GHCR, wo
   `:latest` weiterwandert. Das ist die **Vorstufe**: Sie macht den Stand
   verfügbar, **erreicht die Produktion aber nicht** — nichts in
   `helm/kamerplanter/values.yaml` auf `develop` ändert sich dadurch.
   (Bis 2026-09-10 schrieb Renovate hier die neuen Digests per Pull Request
   nach `develop`; das versorgte kein Deployment und die PR wurde von jedem
   Publish neu rebased, ohne je zu mergen.)
3. **Ein Maintainer schneidet ein Release** — von Hand, über
   `release-publish.yml`. **Der erste manuelle Sprung.** Passiert er nicht, ist
   nichts von Schritt 1 und 2 ausgeliefert, egal wie lange es her ist.
4. **`docker-publish.yml`** läuft auf dem entstandenen `v*`-Tag und pinnt über
   `scripts/ci/pin_chart_image_digests.sh` jedes Kamerplanter-Image in den
   Chart-Values auf `<version>@sha256:<digest>`.
5. **`targetRevision` im GitOps-Repository wird auf die neue Chart-Version gehoben** —
   ebenfalls von Hand, in `nolte/k8s-home-lab`, also **außerhalb dieses
   Repositories**. **Der zweite manuelle Sprung**, und der einzige, den kein
   Workflow dieses Repositories überhaupt sehen kann.
6. **ArgoCD** synct den neuen Stand. Die Pods rollen, weil sich die Pod-Spec
   geändert hat — nicht, weil jemand einen Neustart ausgelöst hat.

!!! warning "Zwei der sechs Sprünge tut ein Mensch"

    Sprung 3 (Release veröffentlichen) und Sprung 5 (`targetRevision` heben)
    sind keine Automatik. Beide sind Handgriffe eines Maintainers, beide können
    vergessen werden, und beide sehen von außen aus wie nichts — es gibt keinen
    roten Lauf, keine offene Pull Request, kein Artefakt, das fehlt. Ein
    gemergter Fix ist deshalb **kein ausgelieferter Fix**.

    Wie weit das auseinanderlaufen kann, ist messbar: Vom 13.08.2026 19:41 UTC
    bis zum 16.08.2026 15:33 UTC verankerte die Produktions-`Application` das
    Chart auf `v0.1.0` (veröffentlicht am 06.08.), während das jüngste
    veröffentlichte Release bereits `v0.2.0` (veröffentlicht am 13.08.) war.

Der Deploy selbst ist also ein **Commit** — im GitOps-Repository —, kein Handgriff am Cluster. Dass die Digests im veröffentlichten Chart vorhanden und wohlgeformt sind, sichert `scripts/check_chart_image_digests.py` direkt nach dem Pinnen im Release-Job ab; welche Version die Instanz tatsächlich ausführt, beantwortet nur die Instanz selbst (siehe [Prüfungen entlang der Auslieferungskette](#pruefungen-auslieferungskette)).

### Rollback

Ein Rollback ist ein Commit im **GitOps-Repository**: `targetRevision` zurück auf eine vorherige Chart-Version setzen.

```yaml
- path: .
  repoURL: oci://ghcr.io/nolte/charts/kamerplanter
  targetRevision: 0.1.0   # statt 0.2.1
```

!!! warning "Nicht jede veröffentlichte Versionsnummer ist ein sicheres Rollback-Ziel"

    `0.2.0` sieht wie der naheliegende Vorgänger von `0.2.1` aus, ist es aber
    nicht — siehe [ArgoCD — `targetRevision` niemals auf den `-dev`-Kanal](argocd.md#basis-application)
    für das eine Release-Tag, bei dem diese Annahme nicht hielt. `0.1.0` steht
    oben, weil es noch seinen ursprünglichen Release-Zeitstempel trägt; im
    Zweifel den Manifest-Digest pinnen statt einer bloßen Versionsnummer.

!!! warning "Kein Rollback unter eine Migration, die einen Index zurückgezogen hat"

    Ein älteres Backend-Image legt beim Start die eindeutigen Indizes wieder an,
    die eine spätere Migration entfernt hat; die Migration läuft danach nie
    wieder. Welche Versionen deshalb als Rollback-Ziel ausscheiden, steht im
    [Changelog](../changelog/unreleased.md) unter „Betrieb (Rollback)“.

ArgoCD zieht die ältere Chart-Version — mitsamt der Digests, die diese Version pinnt — und die Pods rollen zurück. Prüfe das Ergebnis **im laufenden Pod**, nicht in der Values-Datei und nicht am Controller-Status:

```bash
kubectl get pod -n kamerplanter -l app.kubernetes.io/name=backend \
  -o jsonpath='{range .items[*]}{.metadata.name}{"  "}{.status.containerStatuses[0].imageID}{"\n"}{end}'
```

`imageID` nennt den Digest, den der Kubelet tatsächlich gestartet hat. Er muss zu dem passen, den die Chart-Values unter dem zurückgesetzten Tag pinnen.

!!! danger "Nicht am laufenden Cluster editieren"

    `syncPolicy.automated.selfHeal: true` macht jede `kubectl edit`- oder
    `kubectl set image`-Änderung binnen Minuten rückgängig. Ein Rollback, der
    nicht im Git steht, ist kein Rollback, sondern eine Verzögerung.

!!! warning "Was ein Hotfix wirklich kostet"

    Ein Hotfix ist erst live, wenn beide manuellen Sprünge getan sind: Release
    veröffentlichen **und** `targetRevision` heben. Ein gemergter Pull Request
    allein bewegt in der Produktion nichts — auch dann nicht, wenn `develop`
    längst grün ist und die Registry die neuen Bytes hat. Der frühere Weg
    (`workflow_dispatch` + `kubectl rollout restart`) ist keine Abkürzung: Er
    hat, wie oben gemessen, ohnehin nie zuverlässig ein neues Image gezogen.

### Produktion: die `Application` liegt im GitOps-Repository

Die ArgoCD-`Application` für den Talos-Cluster liegt **nicht** in diesem Repository, sondern in `k8s-home-lab` (`src/applications/kamerplanter/deploy/argocd/application.yaml`). Sie zieht das veröffentlichte Chart aus der Registry:

```yaml
- path: .                                              # (1)!
  repoURL: oci://ghcr.io/nolte/charts/kamerplanter
  targetRevision: 0.2.1                                # (2)!
```

1. Das OCI-Artefakt, kein Ordner im Git-Baum. `path: .` ist die Wurzel des Artefakts selbst.
2. Eine **veröffentlichte Chart-Version**, kein Branch — die Release-Version ohne führendes `v`, Release `v0.2.1` ist also Chart `0.2.1`. Nur ein veröffentlichtes Release kann hier stehen, und niemand hebt diesen Wert automatisch an.

!!! info "Nur Release-Versionen — bewusst so"

    Diese Instanz rollt **ausschließlich Release-Versionen** aus. Ein Commit auf
    `develop` erreicht sie nicht, auch dann nicht, wenn er
    `helm/kamerplanter/**` berührt: Der Anker ist eine veröffentlichte
    Chart-Version, und — seit die mit #1222 eingeführten Prüfungen den einen
    Weg geschlossen haben, auf dem diese Annahme schon einmal nicht hielt —
    bewegt sich eine veröffentlichte Version nicht, weil jemand mergt. Bevor es
    diese Prüfungen gab, ist genau das einmal passiert:
    `charts/kamerplanter:0.2.0` wurde unter derselben Versionsreferenz aus
    `develop` überschrieben (siehe [Zwei Kanäle](#zwei-kanaele)).

    Das ist der gewollte Zustand, keine Momentaufnahme — mit einer
    dokumentierten Ausnahme. Vom 16.08.2026 15:33 UTC (`3e53606c8`, der Fix zu
    #1210) bis zum 21.08.2026 15:17 UTC (`405b43a2f`) zeigte die `Application`
    mit `targetRevision` direkt auf `develop` (`path: helm/kamerplanter`,
    `repoURL: https://github.com/nolte/kamerplanter.git`) statt auf eine
    veröffentlichte Chart-Version — um den unter [Invariante: kein
    `image.tag` im Overlay](#invariante-kein-image-tag) beschriebenen
    Image-Pinning-Fix zu entsperren. In diesen fünf Tagen erreichte ein Commit
    auf `develop` diese Instanz **tatsächlich**. `405b43a2f` beendete die
    Ausnahme und stellte den oben gezeigten OCI-Chart-Anker wieder her.

    Der Preis des gewollten Zustands ist die Latenz: Zwischen „gemergt" und
    „läuft" liegen die beiden manuellen Sprünge aus [So kommt eine neue Version
    in die Produktion](#so-kommt-eine-neue-version-in-die-produktion). Wer nach
    einem Merge im Cluster den neuen Stand erwartet, sucht am falschen Ort —
    dort läuft das Release, auf das `targetRevision` zeigt, und das kann mehrere
    Releases hinterherhinken.

#### Wofür ein Release da ist {#wofuer-ein-release}

Ein Release ist gleichzeitig das Auslieferungsvehikel dieser Instanz **und** die Verpackung für alle anderen. Was daran hängt:

| Ergebnis | Für wen |
|---|---|
| Der Anker, auf den `targetRevision` im GitOps-Repository gehoben werden **kann** | die Produktions-Instanz — der Sprung selbst bleibt ein Handgriff |
| Chart-Paket `oci://ghcr.io/nolte/charts/kamerplanter:<version>`, mit Images auf `<version>@sha256:<digest>` gepinnt | Self-Hoster und fremde Cluster — siehe [ArgoCD](argocd.md) |
| `docker-compose-<version>.yml`, `.env.example-<version>`, `openapi.json` als Release-Assets | Self-Hosting ohne Kubernetes, API-Clients |
| MkDocs-Dokumentation auf GitHub Pages (`release-cd-deliver-docs.yml`) | Leser dieser Seite |
| `main` auf den Release-Stand gesetzt (`release-cd-refresh-master.yml`) | alle, die einen stabilen Referenz-Branch brauchen |

#### Invariante: kein `image.tag` im Overlay {#invariante-kein-image-tag}

**Ein Overlay, das diese Instanz konfiguriert, trägt keine per-Controller-`image.tag`-Overrides.** Das ist keine Empfehlung, sondern die Bedingung, unter der der Digest-Pin überhaupt trägt.

Die Arbeitsteilung ist: `targetRevision` wählt die **Chart-Version**, das Chart wählt die **Bytes**. Ein `image.tag` im Overlay bricht die zweite Hälfte auf.

!!! danger "Die Invariante gilt auch unter einer Chart-Version"

    Der Digest-Pin ist keine Eigenschaft des Branches, sondern des Charts:
    `scripts/ci/pin_chart_image_digests.sh` schreibt die Digests **in** die
    Chart-Values, bevor das Release-Chart gepackt wird. Ein `image.tag`-Override
    gewinnt gegen diesen Default — unabhängig davon, ob `targetRevision` auf
    einen Branch, auf ein Release-Tag oder auf eine veröffentlichte Chart-Version zeigt. Er ersetzt den Digest durch
    eine bewegliche Referenz, und `pullPolicy: IfNotPresent` heißt dann: „nimm,
    was auf dem Node im Cache liegt". Damit hängt die Auslieferung wieder daran,
    was ein einzelner Knoten zufällig schon einmal gezogen hat — und das Anheben
    von `targetRevision` bewirkt nichts mehr.

Die Konsequenz ist zweimal gemessen worden, nicht befürchtet:

- Im ersten Vorfall (intern verfolgt als Ticket 1024) behielt ein `rollout
  restart` still ein altes Image; der `inference-service` bediente wochenlang
  einen Stand ohne die `/pest/*`-Routen. <!-- #1024 -->
- Im zweiten (intern verfolgt als Ticket 1210) verankerte das Overlay
  `targetRevision: v0.1.0` mit sechs `image.tag`-Overrides je Controller auf
  `0.1.0` — Images aus Release `v0.1.0`, veröffentlicht am 06.08.2026. Der Fix
  aus #1163 mergte am 14.08.2026 nach `develop` und konnte in diesem Release
  nicht enthalten sein. Behoben wurde das am 16.08.2026 um 15:33 UTC durch
  `3e53606c8`, das `targetRevision` auf `develop` umstellte und alle Overrides
  entfernte. <!-- #1210 -->

Beide Male sah die Lage von außen gesund aus: Registry, Chart und
Controller-Status waren einer Meinung. Nur der laufende Container war es nicht.
Deshalb ist der Beweis immer der Blick **in den Pod**, nie in die Values-Datei.

Die Invariante steht im Klartext neben den Digests, die sie schützt — in
[`helm/kamerplanter/values.yaml`](https://github.com/nolte/kamerplanter/blob/develop/helm/kamerplanter/values.yaml)
und im Overlay selbst. Ändere sie dort, nicht hier.

### Prüfungen entlang der Auslieferungskette {#pruefungen-auslieferungskette}

Die sechs Sprünge fallen **unabhängig voneinander** aus. Eine Prüfung über einen Übergang sagt deshalb nichts über die anderen aus:

| Übergang | Frage | Prüfung |
|---|---|---|
| GHCR → Chart-Pin im Release | Trägt jedes Kamerplanter-Image im gepackten Chart einen Digest? | `scripts/check_chart_image_digests.py` im Release-Job, direkt nach dem Pinnen |
| `develop` → veröffentlichtes Release | Trägt `develop` Commits, die kein veröffentlichtes Release enthält — und wie lange schon? | `release-lag.yml`, täglich 09:00 UTC |
| Release → `targetRevision` im GitOps-Repo | Zeigt die Instanz auf das neue Release? | **keine** — der Wert liegt in einem anderen Repository |
| Chart-Pin → laufender Pod | Führt der Pod die Bytes aus, die das Chart nennt? | **keine Automatik** — von Hand, siehe [Häufige Fragen](#haeufige-fragen) |

!!! danger "Ein grüner Haken impliziert den nächsten nicht"

    Als der zweite Vorfall auffiel, war die damalige tägliche Digest-Prüfung
    (`chart-image-digest-freshness.yml`, bis 2026-09-10) grün — völlig zu
    Recht: Der Chart-Pin *war* aktuell. Genau das machte die Abweichung
    unsichtbar, denn die einzige Prüfung, die es gab, maß den Sprung, der
    funktionierte. <!-- #1210 -->

#### Was `release-lag.yml` leistet — und was nicht

Der Job vergleicht täglich um 09:00 UTC den Stand von `develop` mit dem jüngsten **veröffentlichten** Release. Ein Entwurf zählt ausdrücklich nicht; er wird in der Meldung sogar eigens benannt, weil genau er den Eindruck erzeugt, es sei etwas ausgeliefert. Gemeldet wird über ein einzelnes, deduppliziertes Issue mit dem Label `release-lag`. Der Messbericht `release-lag-report.json` entsteht nur im Arbeitsverzeichnis des Runners und wird nicht als Artefakt hochgeladen — er dient dem Issue-Schritt als Bedingung: fehlt er, war die Messung unbestimmt, der Lauf ist rot und es wird kein Issue geöffnet.

| Einstellung | Standard | Bedeutung |
|---|---|---|
| `RELEASE_LAG_THRESHOLD_DAYS` | `3` | Karenzfenster. Gemeldet wird erst, wenn der **älteste** unveröffentlichte Commit mindestens so alt ist. |
| `RELEASE_LAG_BASE_BRANCH` | `develop` | Der Branch, dessen Rückstand gemessen wird. |

**`RELEASE_LAG_THRESHOLD_DAYS` ist eine Kadenz-Policy, kein unbegründetes
Karenzfenster.** Die Erwartung an dieses Repository lautet: Ein gemergter Fix
soll spätestens binnen **3 Tagen** ausgeliefert sein — veröffentlicht **und**
mit gehobenem `targetRevision` in der Produktions-Instanz, die beiden manuellen
Sprünge aus [So kommt eine neue Version in die
Produktion](#so-kommt-eine-neue-version-in-die-produktion). Der Einstellungswert
setzt nur die **erste** Hälfte dieser Kadenz durch: Er meldet, sobald der
älteste unveröffentlichte Commit die 3 Tage überschritten hat, also sobald die
Veröffentlichung überfällig ist. Die zweite Hälfte kann er nicht prüfen — siehe
die Box „Ein Release beweist nicht, dass der Cluster es genommen hat" weiter
unten, die genau diese Lücke behandelt.
<!-- #1210 -->

Der Job ist ein Zeitplan-Job und kein Pull-Request-Gate, weil der Rückstand **ohne jeden Commit** wächst: Er nimmt mit jeder Stunde zu, in der niemand veröffentlicht, und schrumpft in dem Moment, in dem jemand es tut. Keines dieser beiden Ereignisse ist ein Push.

!!! warning "Mit dem ausgelieferten Standard hätte der Job den Vorfall nicht rechtzeitig gemeldet"

    Das ist nachgerechnet, nicht geschätzt. Der älteste unveröffentlichte Commit
    war am 13.08.2026 um 21:26 UTC entstanden; als am 16.08. um 12:00 UTC
    jemand erneut über denselben Fehler stolperte, war er 2,6 Tage alt — unter
    der Schwelle von 3 Tagen. Der erste Lauf, der Alarm geschlagen hätte, wäre
    der vom 17.08. um 09:00 UTC gewesen, also gut einen Tag nach dem Vorfall.

    Die Schwelle ist bewusst ein Kompromiss: Ein engeres Fenster meldet
    gewöhnliche Wochenendentwicklung als Rückstand. Sie lässt sich ohne
    Codeänderung messen — beim manuellen Start des Workflows über den Eingabe­wert
    `threshold_days`. <!-- #1210 -->

!!! danger "Ein Release beweist nicht, dass der Cluster es genommen hat"

    `release-lag.yml` misst ausschließlich die Repository-Seite. Es sieht, dass
    ein Release *existiert* — nicht, dass `targetRevision` darauf gehoben wurde
    und schon gar nicht, welche Bytes ein Pod ausführt. Der Sprung 5 liegt in
    `nolte/k8s-home-lab` und ist für jeden Workflow dieses Repositories
    unerreichbar. Diese Lücke ist offen und darf nicht als geschlossen gelesen
    werden.

---

## GHCR-Pakete abrufen

Alle Images sind öffentlich lesbar. Für lokale Tests:

=== "Backend"

    ```bash
    docker pull ghcr.io/nolte/kamerplanter-backend:latest
    docker pull ghcr.io/nolte/kamerplanter-backend:1.2.0
    ```

=== "Frontend"

    ```bash
    docker pull ghcr.io/nolte/kamerplanter-frontend:latest
    docker pull ghcr.io/nolte/kamerplanter-frontend:1.2.0
    ```

=== "Helm-Chart"

    ```bash
    helm pull oci://ghcr.io/nolte/charts/kamerplanter --version 1.2.0
    helm install kamerplanter oci://ghcr.io/nolte/charts/kamerplanter --version 1.2.0
    ```

---

## Häufige Fragen {#haeufige-fragen}

??? question "Warum schlägt der Backend-CI fehl, obwohl die Tests lokal laufen?"
    Prüfe, welche Python-Version du verwendest (`python --version`). Die CI testet das Backend mit `python-version: '3.15'` — das ist zugleich die Untergrenze aus `requires-python` und die Version des Backend-Images. Den Knowledge-Service testet `side-services.yml` ebenfalls mit 3.15; Inference-, Embedding- und Reranker-Service bleiben auf 3.14, bis onnxruntime Wheels für 3.15 veröffentlicht. Abweichende Python-Versionen können zu unterschiedlichem Verhalten führen. Prüfe auch, ob alle Abhängigkeiten mit `uv sync --locked --extra dev` installiert wurden.

??? question "Warum wird kein neues Image gebaut, obwohl ich auf develop gepusht habe?"
    Das Pfad-Filtern in `docker-publish.yml` stellt sicher, dass nur tatsächlich betroffene Komponenten gebaut werden. Wenn du z. B. nur eine Spec-Datei geändert hast, wird kein Image gebaut. Bei `v*`-Tags wird das Filtern umgangen.

??? question "Wie aktualisiere ich das Helm-Chart manuell?"
    Du kannst `docker-publish.yml` über `workflow_dispatch` manuell auslösen. Navigiere dazu in GitHub zu **Actions → Build & Publish Container Images → Run workflow**.

??? question "Wann wird main aktualisiert?"
    `main` wird ausschließlich automatisch durch `release-cd-refresh-master.yml` nach einem veröffentlichten Release aktualisiert. Direkte Pushes auf `main` sind nicht vorgesehen.

??? question "Wie sehe ich, welche Image-Version gerade läuft?"

    Frag die Instanz selbst:

    ```bash
    curl -s https://deine-instanz.example.com/api/health
    ```

    ```json
    {
      "status": "healthy",
      "version": "1.0.0",
      "mode": "light",
      "supported_majors": [1],
      "build_revision": "37cbc06fcf0c7d69c07f7abbd3d485cb241070da"
    }
    ```

    `build_revision` ist der vollständige, 40-stellige Git-Commit des laufenden
    Builds — die Kennung, die du gegen `git log` hältst, um zu sehen, ob ein
    bestimmter Fix drin ist.

    !!! info "Nur über Betreiber-Konfiguration: `build_revision`"

        Das Feld ist **standardmäßig abgeschaltet** und erscheint erst, wenn die
        Instanz mit `HEALTH_EXPOSE_BUILD_REVISION=true` betrieben wird. Der
        Grund: `/api/health` ist unauthentifiziert. Öffentlich ist nicht der
        Commit-Hash — das Repository ist ohnehin offen —, sondern die Zuordnung
        *dieser Host läuft auf jenem Commit*, denn aus ihr folgt der exakte
        Rückstand gegenüber `develop` und damit die Liste der Fehlerbehebungen,
        die dieser Instanz fehlen. Details unter
        [Umgebungsvariablen — Health-Endpunkt](../reference/environment-variables.md#health-endpunkt).

        Für eine Produktionsinstanz, deren Auslieferungsstand von außen prüfbar
        sein soll, ist `HEALTH_EXPOSE_BUILD_REVISION=true` deshalb die
        **empfohlene** Einstellung — die Abwägung oben bleibt bestehen, sie
        kippt nur zugunsten der Prüfbarkeit, sobald ein Vorfall wie #1210 zeigt,
        was die Alternative kostet: ohne das Feld bleibt „läuft der Fix schon?"
        nur über `kubectl`-Zugriff auf den Cluster beantwortbar.

        **Seit #1236 setzt der Chart die Variable selbst.**
        `helm/kamerplanter/values.yaml` führt `HEALTH_EXPOSE_BUILD_REVISION:
        "true"` als Chart-Default. Ein früherer Stand dieses Absatzes behauptete,
        die Variable sei „im GitOps-Overlay zu setzen, nicht in diesem
        Repository" — das war falsch: Produktion deployt genau diesen Chart
        (ArgoCD `targetRevision` gegen `oci://ghcr.io/nolte/charts/kamerplanter`),
        und Helm mischt die `valuesObject`-Env-Map des Betreibers **in** die des
        Charts, statt sie zu ersetzen. Nachgemessen durch Rendern des
        veröffentlichten Charts 0.2.1 mit dem `valuesObject` der
        Produktions-`Application`: Chart-Default und Betreiber-Overrides
        überleben beide. Eine Instanz aus einem Chart-Release **nach dem
        2026-09-01** antwortet also von selbst; ältere Releases,
        docker-compose-Installationen und ausdrückliche Overrides brauchen die
        Variable weiterhin gesetzt.

        Wer *nicht* offenlegen will, überschreibt den Wert in den eigenen Values
        — und sollte dann `scripts/ci/check_deployed_build.py` nicht gegen diese
        Instanz laufen lassen, denn „nicht offengelegt" ist dort bewusst ein
        lautes *unbestimmt* und nie ein sauberes Ergebnis.
        <!-- #1210, #1236 -->

    Die Antwort kennt **drei unterscheidbare Zustände**, und die Unterscheidung
    trägt:

    | Antwort | Bedeutung |
    |---|---|
    | Der Schlüssel **fehlt** ganz | Die Instanz wurde bewusst so konfiguriert. Nichts ist kaputt — sie gibt nur keine Auskunft. |
    | `"unknown"` | Die Instanz *will* antworten, aber es ist keine Revision eingebacken (Entwicklungs-Image, ungestempelter Build). |
    | Ein 40-stelliger Hexadezimal-Wert | Die echte Antwort. |

    Der Wert wird vor der Ausgabe gegen das Muster `^[0-9a-f]{7,40}$` geprüft
    (nach dem Abschneiden von Leerraum, damit ein in YAML umbrochener oder in
    der Shell gequoteter Wert überlebt). Alles, was nicht passt, wird zu
    `"unknown"` — nie zu einem erfundenen oder abgeleiteten Wert.

    !!! warning "`build_revision` ist ein Betriebssignal, keine Attestierung"

        Wer das Deployment kompromittiert hat, kann die Instanz jeden beliebigen
        Hash melden lassen. Der belastbare Nachweis bleibt `gh attestation
        verify` zusammen mit dem Digest, den der Pod tatsächlich ausführt:

        ```bash
        kubectl get pod -n kamerplanter -l app.kubernetes.io/name=backend \
          -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID}{"\n"}{end}'
        ```

        `imageID` nennt den Digest, den der Kubelet gestartet hat — die einzige
        Angabe, die weder von der Values-Datei noch vom Controller-Status
        abhängt.

    !!! note "`version` ist nicht die Build-Kennung"

        `version` ist die Anwendungs- und API-Version (dieselbe, die in der
        OpenAPI-Beschreibung unter `info.version` steht). Sie bleibt über viele
        Builds hinweg gleich und beantwortet die Frage „welche Bytes laufen
        hier?" nicht.

    **Für ein Image, das gerade nicht läuft.** Die Labels
    `org.opencontainers.image.*` sind in jedes Image eingebettet; `docker inspect
    <image>` liest sie aus, der GHCR-Package-Tab auf GitHub zeigt sie ebenfalls.
    Damit prüfst du, was *in* einem Artefakt steckt — nicht, welches Artefakt
    dein Cluster gerade ausführt.

??? question "Zählt der Aufruf von /api/health gegen ein Rate-Limit?"

    Ja. `/api/health` ist unauthentifiziert und macht echte Arbeit — je nach
    Konfiguration synchrone Anfragen an TimescaleDB und den Knowledge Service —,
    war also ein billiger Verstärkungspunkt in interne Dienste hinein. Der
    Endpunkt ist deshalb pro Client-IP begrenzt; einstellbar über
    `RATE_LIMIT_HEALTH` (Standard `60/minute`).

    Die Kubernetes-Proben sind davon **nicht** betroffen: Sie zeigen auf
    `/api/v1/health/live` beziehungsweise `/api/v1/health/ready` und bleiben
    unbegrenzt. <!-- #1210 -->

??? question "Ist mein gemergter Fix schon ausgeliefert?"

    Drei Fragen — aber sie sind **nicht gleichrangig**, und sie widersprechen
    sich manchmal:

    1. **Gibt es ein veröffentlichtes Release, das den Commit enthält?**
       `gh release list` zeigt Entwürfe als `Draft` — ein Entwurf zählt nicht.
       Beobachtet wird das laufend von `release-lag.yml`.
    2. **Zeigt `targetRevision` im GitOps-Repository auf dieses Release?** Der
       Wert liegt in `nolte/k8s-home-lab` und wird von Hand gehoben.
    3. **Führt der Pod die passenden Bytes aus?** Über `imageID` und, wo
       aktiviert, `build_revision` — siehe die Frage oben.

    !!! danger "Ein `image.tag`-Override macht Schritt 2 unzuverlässig"

        Schritt 2 ist **kein** verlässlicher Ersatz für Schritt 3. Der Grund
        ist nicht hypothetisch: Es ist derselbe Override-Mechanismus, der
        unter [Invariante: kein `image.tag` im Overlay](#invariante-kein-image-tag)
        beschrieben ist. Sobald ein Overlay einen per-Controller-`image.tag`-
        Override trägt, ist das laufende Image von `targetRevision` entkoppelt
        — den Anker anzuheben garantiert dann keine Änderung der laufenden
        Bytes mehr, weil der Override entscheidet, was gezogen wird, nicht der
        Digest-Pin des Charts.

        Beide unter [dieser Invariante](#invariante-kein-image-tag)
        dokumentierten Fälle sind genau das: der veraltete `rollout restart`
        (#1024) und die sechs per-Controller-Overrides, die die
        Produktions-Instanz vom 13.08.2026 19:41 UTC bis zum 16.08.2026
        15:33 UTC auf das Chart `v0.1.0` und seine `0.1.0`-getaggten Images
        verankerten (#1210) — ein Zustand, der erst aufgehoben war, als ein
        einziger Commit sowohl `targetRevision` änderte als auch jeden
        Override entfernte, weil keine der beiden Änderungen allein genügt
        hätte.

        Wenn sich Schritt 2 und Schritt 3 widersprechen, gewinnt **immer** die
        Beobachtung am Pod selbst — `imageID`, `build_revision`, oder ersatzweise
        jedes andere Feld, dessen Einführungscommit du kennst — **nie** das
        Manifest allein. <!-- #1210 -->

    Die Reihenfolge oben ist keine UND-Verknüpfung, die alle drei Häkchen
    verlangt, bevor der Fix als ausgeliefert gilt — es ist eine
    Eskalationsleiter: Schritt 3 sticht Schritt 2, sobald beide vorliegen. Die
    vollständige Kette steht unter [So kommt eine neue Version in die
    Produktion](#so-kommt-eine-neue-version-in-die-produktion).

??? question "Steckt Commit Y in Image X — ganz ohne `build_revision` und ohne Cluster-Zugriff?"

    Ja. Diese Frage ist nicht dieselbe wie „was läuft gerade?" (siehe oben),
    aber sie lässt sich beantworten, ohne das Flag zu setzen und ohne
    überhaupt Zugriff auf einen Cluster zu haben — die Registry selbst kennt
    die Herkunft jedes Tags, öffentlich und ohne Login, weil das Paket
    öffentlich lesbar ist.

    ```bash
    # 0. Eintragen, was du prüfen willst.
    IMAGE="nolte/kamerplanter-backend"
    TAG="0.0.23"
    FIX_COMMIT="<fix-commit>"

    # 1. Anonymen Pull-Token holen (das Paket ist öffentlich, kein Login nötig)
    TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:${IMAGE}:pull&service=ghcr.io" \
      | jq -r '.token')

    # 2. Manifest des Tags abrufen und die OCI-Revision-Annotation entnehmen.
    #    Der Index-Medientyp muss im Accept-Header stehen bleiben: die Tags sind
    #    Multi-Arch, die Annotation hängt am Index, und wer nur das Image-Manifest
    #    anfragt, bekommt einen Body, in dem sie null ist.
    REV=$(curl -s -H "Authorization: Bearer ${TOKEN}" \
         -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json" \
         "https://ghcr.io/v2/${IMAGE}/manifests/${TAG}" \
      | jq -r '.annotations."org.opencontainers.image.revision"')
    echo "${REV}"
    # b40b3ccd8393a612876bdf8c48ad0144f81e32c3

    # 3a. Prüfen, ob der Fix-Commit in dieser Revision steckt.
    #     Erst beide Commits absichern: `--is-ancestor` liefert Exit-Code 128,
    #     wenn *einer der beiden* lokal unbekannt ist (flacher Checkout,
    #     fehlender Tag, veralteter Fetch) — wer das im `||`-Zweig auffängt,
    #     meldet ein selbstbewusstes „nicht enthalten" für eine Frage, die gar
    #     nicht beantwortet wurde.
    if ! git cat-file -e "${REV}^{commit}" 2>/dev/null \
       || ! git cat-file -e "${FIX_COMMIT}^{commit}" 2>/dev/null; then
      echo "Revision oder Fix-Commit lokal nicht bekannt — erst fetchen, bevor du irgendetwas schlussfolgerst"
    elif git merge-base --is-ancestor "${FIX_COMMIT}" "${REV}"; then
      echo "enthalten"
    else
      echo "nicht enthalten"
    fi

    # 3b. Alternative: alle Tags nennen, die den Fix-Commit tragen
    git tag --contains "${FIX_COMMIT}"
    ```

    Setze `IMAGE`, `TAG` und `FIX_COMMIT` in Schritt 0 auf die Werte, die du
    prüfen willst — jeder spätere Schritt liest sie zurück, weiter unten ist
    nichts fest verdrahtet. Beide `git`-Befehle laufen lokal gegen deinen
    Checkout des Repositories; fehlt einer der beiden Commits, erst `git fetch
    origin <commit>` ausführen und die Prüfung danach wiederholen.

    !!! warning "Das beantwortet eine andere Frage als Schritt 3 der vorigen Frage"

        Diese Kette identifiziert ein **Artefakt** — sie sagt, was in einem
        Image steckt, das irgendwo in einer Registry liegt. Sie sagt **nicht**,
        welches Artefakt dein Cluster gerade ausführt, und ersetzt Schritt 3
        von „Ist mein gemergter Fix schon ausgeliefert?" nicht. Sie beantwortet
        eine andere Frage: „steckt Commit Y in Image X?" statt „läuft Image X
        gerade?". Für Letzteres bleibt der Blick in den laufenden Pod (`imageID`,
        `build_revision`) der einzige belastbare Weg. <!-- #1210 -->

---

## Siehe auch

- [Kubernetes-Deployment](kubernetes.md)
- [Helm-Chart-Konfiguration](helm.md)
- [Lokale Entwicklungsumgebung](../development/local-setup.md)
