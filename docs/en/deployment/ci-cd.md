# CI/CD Pipeline

The Kamerplanter CI/CD pipeline runs entirely on **GitHub Actions**. It covers automated quality checks for backend and frontend, building and publishing container images, and automated Helm chart publication. A release is started by a maintainer by hand; everything after that runs automatically in the correct order.

---

## Prerequisites

- Write access to the GitHub repository (`nolte/kamerplanter`)
- No manual secret configuration required — all workflows use the automatically available `GITHUB_TOKEN`
- Container images are pushed to the **GitHub Container Registry (GHCR)** under `ghcr.io/nolte/`

---

## Branch Strategy

```
feature/* ──► develop ──► (Release Tag v*) ──► main
```

| Branch | Purpose |
|--------|---------|
| `feature/*` | Development work; CI runs on pull requests targeting `develop` |
| `develop` | Integration branch; triggers CI and image builds |
| `main` | Represents the current stable release state; updated automatically after each release |

!!! note "Note"
    `main` is not used directly for development. Commits reach `main` through `develop` and Git tags. The `release-cd-refresh-master.yml` workflow handles this automatically after a published release.

---

## Workflow Overview

| File | Trigger | Purpose |
|------|---------|---------|
| `backend.yml` | Push/PR on `develop`, path `src/backend/**` | Lint + test backend |
| `frontend.yml` | Push/PR on `develop`, path `src/frontend/**` | Lint + test + build frontend |
| `docker-publish.yml` | Push on `develop` or `v*` tag | Build and publish container images + Helm chart |
| `skaffold-verify.yml` | PR on `develop`, path `skaffold.yaml`, `helm/**`, Dockerfiles | Helm lint + Skaffold diagnose |
| `release-drafter.yml` | Push on `develop` | Automatically update release notes draft |
| `release-publish.yml` | **Manual only** (`workflow_dispatch`) | Publish a release draft — the only step that turns a draft into a release |
| `release-cd-deliver-docs.yml` | Published release | Deploy MkDocs documentation to GitHub Pages |
| `release-cd-refresh-master.yml` | Published release | Update `main` branch to release state |
| `release-lag.yml` | Scheduled, daily at 09:00 UTC (+ manual) | Reports when `develop` carries commits no **published** release contains |
| `renovate-health.yml` | Scheduled, daily at 09:20 UTC (+ manual) | Reads the Dependency Dashboard (#12) and reports a Renovate problem or manager-inventory drift; also asks the registries when the repository behind each pinned third-party image last received a tag |
| `lane-inputs.yml` | weekly on `develop`, manual | Measures which files the filtered jobs read, compares with `.github/lane-inputs/` and proposes differences as a bot pull request ([details](#lane-inputs)) |
| `reach-audit.yml` | weekly (Sunday 02:43 UTC), manual | Runs the capability reach audit including the full-stack T2 probes on a runner; advisory, no merge gate ([details](#reach-audit)) |

---

## Ownership per Required Check {#zustaendigkeit-pflicht-checks}

Every pull request must pass four checks before it can be merged into `develop`. This table shows which workflow and job delivers each one and how it reports on *every* pull request – a required check that never reports stays "Pending" and blocks the merge.

| Required check | Workflow / job | Trigger | Reporting on every pull request |
|----------------|----------------|---------|---------------------------------|
| `static / Static CI Tests` | `build-static-tests.yaml` / `static` (reusable pre-commit run) | `push` on all branches, no `paths:` | always runs |
| `lint-test-build (22)` | `frontend.yml` / `lint-test-build` | `pull_request` without `paths:` | The job always runs; its steps are gated by a relevance filter (`RUN_FRONTEND`) |
| `Write-route and tree guards` | `backend-guards.yml` / `guards` | `push` on all branches, no `paths:` | always runs, no relevance filter |
| `Integration tests (ArangoDB)` | `backend-guards.yml` / `integration-verdict` | `push` on all branches, no `paths:` | always runs; it evaluates the detection and the four parallel shards |

!!! note "Why no required check is filtered with `paths:`"
    A required check must not be filtered with a workflow-level `paths:`: if the workflow is skipped, the check never reports and stays "Pending", so the pull request cannot be merged. The job that reports the check therefore runs on every pull request (or push). Only the expensive work is skipped: `lint-test-build (22)` skips its steps, `Integration tests (ArangoDB)` its four shards. The result is then green without anything having run. A change only under `src/backend/tests/unit/` does not start the shards. Failed, cancelled or unexpectedly skipped shards turn the check red.

You can read the list of required checks from the branch protection of `develop`:

```bash
gh api repos/nolte/kamerplanter/branches/develop/protection \
  --jq '.required_status_checks.contexts'
```

Other workflows (for example `backend.yml` with lint and unit tests, coverage, the `lighthouse` job (bundle budget and Lighthouse CI), or the security scans) are path-filtered and advisory; they do not block the merge.

---

## Deliberately Retained Duplication and Why {#bewusste-duplikation}

Some checks run in more than one place. That is intentional, not an oversight; the table below records why you should not "clean them up".

| Duplication | Why it stays |
|-------------|--------------|
| `static` runs ruff and the plant-profile consistency check although `backend.yml` also checks them | `static` is the unfiltered required run. `backend.yml` is path-filtered and advisory; without the copy, ruff would go unchecked for every change outside its paths. The copy costs seconds. Expensive checks (frontend ESLint/tsc, mypy ratchet) are skipped by `static` with an announcement that points to the owning run. |
| The `lighthouse` job (bundle budget and Lighthouse CI) builds the frontend separately from `lint-test-build (22)` | A broken budget should turn visibly red without changing the required check and thereby blocking automerge. If it reused that build, it would also have to wait behind the long required job. The two performance gates share one build inside that job. |
| Individual tests that read frontend files or scripts run in `backend-guards.yml` and in `backend.yml` | `backend-guards.yml` delivers the required check and runs on every push. The copy in the unit run costs seconds. The two large directories `tests/unit/guards` and `tests/unit/api`, in contrast, run only in `backend-guards.yml`: they were more than half of the unit tier, and the coverage threshold applies to the run without them. |
| `deadcode` (knip) is a separate job next to the CVE and licence gates | A permanently red advisory run would otherwise carry its red into the CVE and licence gates. |
| `npm ci` and `uv sync` run in several jobs | Each installation sits in a job that stays separate for one of the reasons above. All use the package cache; merging the installs would mean merging the jobs. |

---

## Backend CI (`backend.yml`)

The backend CI workflow runs on every push to `develop` and on pull requests whenever files under `src/backend/` are changed.

### What is checked

1. **Ruff lint** — checks Python code for style and quality issues (`ruff check .`)
2. **Ruff format** — ensures the code is correctly formatted (`ruff format --check .`)
3. **Unit tests** — runs the tests under `tests/unit/` with pytest in parallel, without `tests/unit/guards` and `tests/unit/api`; those two directories run in the required check `Write-route and tree guards`
4. **Test coverage** — measures coverage in the same test run (no second run) and fails the job below 60 %

```yaml title=".github/workflows/backend.yml (simplified)"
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
          # Reads the uv version from [tool.uv].required-version. No workflow
          # spells out a uv version of its own.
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

!!! tip "Local check before pushing"
    ```bash
    cd src/backend
    ruff check .
    ruff format --check .
    pytest tests/unit/ -v --tb=short
    ```

### Installing dependencies

Backend dependencies are installed from `uv.lock`, the hash-bearing lock resolved from `pyproject.toml` (internal reference: dependency requirement NFR-009). The `[dev]` extra includes pytest, ruff, and other development tools:

```bash
uv sync --locked --extra dev
```

---

## Renovate health (`renovate-health.yml`)

Renovate reports its own failures **only** in the Dependency Dashboard (issue #12) — not as a red run, not as a missing pull request. A manager that finds nothing any more looks exactly like "there is nothing to update".

That is what happened between 2026-08-02 and 2026-09-10: Renovate's `pip-compile` manager extracted **nothing** for six weeks, the backend locks aged untouched, and every lane stayed green. The only signal was a `⚠️ WARN: pip-compile error` line in the dashboard.

So this workflow reads the body of #12 daily and compares:

* **Repository problems** — every `WARN`/`ERROR` line under `## Repository problems` is a finding and is quoted verbatim.
* **The manager inventory** — `pep621` must extract from all five locked PEP 621 trees (backend + four service images), `pip-compile` must not appear at all, and **no second manager** (`poetry`, `pip_requirements`, `pip-compile`) may read a file inside any of those five trees.

    !!! note "Why the rule is not \"`poetry` must not appear\""
        Measured with `task renovate:dry-run` (Renovate 44.94.1, 2026-09-16): `enabled: false` disables a manager's **dependencies**, not its **extraction**. `poetry` keeps reading the two lock-less libraries under `src/libs/`. A rule of the form "`poetry` must not appear" would have alerted on a correct repository every day.
* **The lock beside each package file** — the dashboard lists *no* lock files, so this one fact is read from the checkout. The report says so explicitly.

On a finding the run opens or updates **a single deduplicated issue** (label `renovate-health`) instead of merely going red — a red scheduled run is invisible after a week of red scheduled runs. Conversely, when the run *cannot decide* (issue unreachable, empty body, unparseable dashboard) **the run goes red and no issue is opened** — an undetermined check must not read as a clean one (NFR-018 §2).

The expectation itself lives in `scripts/ci/check_renovate_dashboard.py` (`EXPECTED_PEP621_FILES`, `KNOWN_LOCKLESS_PEP621_FILES`); a new Python tree is added there rather than the rule being quietly widened.

### Orphaned image coordinates (job `stale-image-upstreams`)

Renovate answers the question "is there a newer tag in **this** repository?". It does not ask "does this repository still receive tags at all?".

That is what happened in autumn 2026: the frontend image was built on `nginxinc/nginx-unprivileged`. Since 2026-10-19 upstream has published under `nginx/nginx-unprivileged` only. The old repository kept resolving but received no further tag — the pin looked up to date for a month, and ten security fixes never arrived as a pull request.

The second job in `renovate-health.yml` therefore asks daily, for every third-party image, when its repository last saw activity:

* **The inventory is read from the checkout**, not from a list: every reference of the form `name:tag@sha256:…` in Dockerfiles, Compose files, workflows, `.pins/` and Taskfiles, plus every image block in the Helm values (a `repository:` with `tag:` or `digest:` in the same block, or under an `image:` key). Our own images (`kamerplanter-*`) do not count. The run log names every image it looked at.
* **Docker Hub** provides the date of the newest tag push. **ghcr.io** has no push date; there the job reads the build date of the newest tags. The report says per image which of the two signals it read.
* **The window is 45 days.** Images that release rarely get a wider window, with the reason, in `THRESHOLD_OVERRIDES_DAYS` in `scripts/ci/check_stale_image_upstreams.py` (currently `curlimages/curl`, `busybox`, `ghcr.io/hadolint/hadolint`).

!!! note "What the window does — and what it does not"
    Measured on 2026-11-20, the newest activity of 14 of the 17 images was at most 15 days old; the largest gap between two push days of an image on the default window was 36 days. A 30-day window would therefore have alerted on a healthy repository.

    The flip side: on the day the nginx case was noticed by other means (day 31), the job would still have been silent. It would have reported on 2026-12-03. The check bounds how long the silence can last; it does not detect a move on day one.

As with the dashboard job, a finding lands in **a single deduplicated issue** (label `stale-image-upstream`), which the job updates and closes again. A repository the registry no longer knows also counts as a finding (the registry already answers the request for the tag list with "not found"), and so does an image on a registry the job cannot read — such an image is reported, not waved through silently.

When the job *cannot decide* — a registry is unreachable or rate-limits, the inventory is empty, a pin is unreadable — **the run goes red and no issue is created**. All registry queries are anonymous: the script and its requests are handed no token. The job's `GITHUB_TOKEN` (`issues: write`) is used by the issue step that follows, and by nothing else.

When the issue opens: check with the upstream project whether it moved. If it did, change the image name in every place listed and in `renovate.json5` in the same pull request. If the project merely releases rarely, record a wider window with the measured cadence as the reason.

### `task renovate:dry-run` — prove the configuration before merging

`renovate.json5` is the one configuration file in this repository that nothing verifies **before** a merge: a rule that matches nothing, an accidentally disabled manager, a typo in `managerFilePatterns` — all parse cleanly and are only discovered on the next Renovate run, hours later and on `develop`. That is exactly how the `pip-compile` manager went silent for six weeks.

```bash
task renovate:dry-run                      # manager inventory + proposed updates
LOG_LEVEL=debug task renovate:dry-run      # plus every extracted file individually
```

The command runs the pinned `renovate/renovate` CLI in Docker with `--platform=local --dry-run=full` against **this working tree** — including uncommitted changes, which is the point. `src/backend/.venv`, `src/frontend/node_modules` and `node_modules` are hidden by **masking the mount**, not by overriding `ignorePaths`: an override would prove a *different* configuration than the one production runs.

`GITHUB_TOKEN` is passed through when set; without it the datasource lookups run anonymously and hit the rate limit quickly — the manager inventory is still correct, the proposed updates are not.

Measured 2026-09-16 (Renovate 44.94.1) against this state:

| Manager | Files | Note |
|---|---|---|
| `pep621` | 5 | backend + four service images, each with its `uv.lock` as `lockFiles` |
| `poetry` | 2 | `src/libs/kp_errortracking`, `src/libs/kp_vectordb` — libraries without a lock; their dependencies are disabled repository-wide |
| `pip_requirements` | 2 | `docs/` and `tools/rag-eval/` only |
| `pip-compile` | — | no longer appears |

That is the measurement `renovate-health.yml` holds the dashboard inventory against.

---

## Frontend CI (`frontend.yml`)

The frontend CI workflow runs on every push to `develop` and on pull requests whenever files under `src/frontend/` are changed.

### What is checked

1. **TypeScript check** — strict type check without output (`tsc --noEmit`)
2. **ESLint** — quality check of the TypeScript/React code
3. **Vitest** — all unit and component tests
4. **Vite build** — ensures the production build compiles without errors

```yaml title=".github/workflows/frontend.yml (simplified)"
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

1. All frontend jobs run on Node 26, like local development. For historical reasons the check is still named `lint-test-build (22)` because it is the required context in `.github/settings.yml`. The frontend Dockerfile builds with `node:26-alpine` too (see [Frontend image](#frontend-image) below).

!!! tip "Local check before pushing"
    ```bash
    cd src/frontend
    npx tsc --noEmit
    npm run lint
    npm run test
    npm run build
    ```

### Build artifact

On a push to `develop` (not on PRs), the finished `dist/` directory is uploaded as a GitHub Actions artifact and retained for 7 days. This allows quick inspection of the build output without local compilation.

### Performance budgets & CI gates (`lighthouse`)

Besides `lint-test-build`, the same workflow runs one standalone job, `lighthouse` (check name `Bundle budget and Lighthouse CI`), that watches frontend load performance (internal reference: UI-NFR-003). It builds the frontend once and runs two gates over that build. The job is not a required check — a violation surfaces visibly without blocking automerge. The Lighthouse run also happens when the bundle budget is broken, so both results land in the same run.

**Bundle budget — hard gate.** After the build, the job runs `npm run bundle:check` (script `scripts/check-bundle-budget.mjs`) to check the initial JavaScript and CSS bundle plus the dedicated `/dashboard` route chunk against the budgets in `bundle-budget.json`:

| Check | Budget (gzip) | Measured actual |
|---|---|---|
| Initial JavaScript bundle | 490 KB | ~471.8 KB |
| Initial CSS bundle | 50 KB | under budget |
| `/dashboard` route chunk | 12 KB | under budget |

The job runs only on pull requests that change the frontend (the same detection as `lint-test-build`) and on every push to `develop`. Exceeding a budget fails the job; the bundle analyzer report (treemap via `rollup-plugin-visualizer`) is uploaded as the `bundle-stats` artifact. This budget is achievable thanks to a `manualChunks` vendor strategy in `vite.config.ts`: React, MUI core, Redux Toolkit, and react-i18next are eagerly grouped into stable, long-lived vendor chunks, while heavy route-scoped libraries (`recharts`, `@mui/x-*`, `react-grid-layout`) stay lazy.

!!! note "300 KB target not yet reached"
    UI-NFR-003 sets a target of 300 KB gzip for the initial JavaScript bundle. The current 490 KB budget only locks in the measured baseline against further silent growth — it does not yet meet the target. The main driver is the eagerly-loaded i18n translation bundle (~160 KB gzip). Reaching the 300 KB target requires lazy-loading the translations and is tracked as an open follow-up. <!-- UI-NFR-003 R-013 -->

!!! tip "Local check before pushing"
    ```bash
    cd src/frontend
    npm run build
    npm run bundle:check
    ```

**Lighthouse — mostly report-only.** The job then runs `npm run lhci` (Lighthouse CI, mobile emulation with throttled 4G network) against the built `dist/` folder and checks the Core Web Vitals thresholds from UI-NFR-003 (First Contentful Paint < 1.5 s, Largest Contentful Paint < 2.5 s, Time to Interactive < 3.5 s, Cumulative Layout Shift < 0.1, Total Blocking Time < 200 ms) plus the performance score (≥ 0.9) and the accessibility score. The performance assertions in `lighthouserc.json` are at `warn` level and only surface regressions in the report. The accessibility score is at `error` level with a floor of 0.98: a drop below it turns the job red. The full report is uploaded as the `lighthouse-report` artifact.

---

## Container Build and Publication (`docker-publish.yml`)

This workflow builds and publishes all container images and the Helm chart. It is triggered by:

- Push to `develop` (when backend, frontend, or Helm files are changed)
- Push of a `v*` tag (release) — all components are built regardless of path changes
- Manually via `workflow_dispatch`

### Path-based filtering

To avoid rebuilding all images on every change, a `changes` job first determines which components are affected:

```
src/backend/**  →  build-backend
src/frontend/** →  build-frontend
helm/**         →  publish-helm-charts
```

On a `v*` tag or manual trigger, the filtering is skipped — all components are always built.

!!! info "What a filter is measured against"
    Every path filter — at a workflow's `on:` or as a `dorny/paths-filter` step — is checked against what the job actually *reads*, not against what the workflow text *mentions*. `scripts/ci/lane_inputs.py` records a job's read set under `strace` (subprocesses included) and stores it as a manifest under `.github/lane-inputs/`; the guard `test_lane_filters_cover_measured_inputs.py` holds every filter against it and goes red when a filtered job has no manifest, the manifest is older than the job, or a read path lies outside the filter. The rule is NFR-018 §4.3. These checks need a fresh measurement as soon as a job changes, so they run only in the weekly `lane-inputs.yml` run on `develop` and in no pull-request check; a bot pull request fixes a drift there ([details](#lane-inputs)).

### Backend image

The backend image is based on `python:3.15-slim` and uses a multi-stage Dockerfile with a shared `base` stage plus separate `dev` and `prod` targets (`docker build .` without `--target` builds `prod` by default, since it is the last stage). The `dev` stage runs as root for Skaffold hot-reload; the `prod` stage runs as a non-root user (UID 1000):

```dockerfile title="src/backend/Dockerfile (simplified, prod stage)"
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

The image is pushed to `ghcr.io/nolte/kamerplanter-backend`. Dependencies come exclusively from the hash-bearing `uv.lock` (internal reference: NFR-009): `uv sync --locked` refuses a lock that no longer satisfies `pyproject.toml` and verifies every artifact against its hash — the dependencies live in their own cacheable layer under `/opt/venv`, and the application is imported from `/app`.

### Frontend image {#frontend-image}

The frontend image also uses a multi-stage Dockerfile: first the React app is built with Node.js 24, then the static files are copied into a slim, **unprivileged** nginx image (does not run as root, compatible with `runAsNonRoot`):

```dockerfile title="src/frontend/Dockerfile (simplified)"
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

The image is pushed to `ghcr.io/nolte/kamerplanter-frontend`. The internal port is `8080` (unprivileged nginx can't bind to port 80), mapped to the public port 8080 in Docker Compose, and to port 80 on the service in the Helm chart.

### Image tags

Docker metadata is automatically generated via `docker/metadata-action`:

| Tag scheme | Example | When |
|-----------|---------|------|
| `latest` | `kamerplanter-backend:latest` | Push on `develop` |
| Commit SHA | `kamerplanter-backend:a3f7c2b` | Always |
| Branch name | `kamerplanter-backend:develop` | Push on branch |
| Semantic version | `kamerplanter-backend:1.2.0` | `v1.2.0` tag |
| Major.Minor | `kamerplanter-backend:1.2` | `v1.2.0` tag |

!!! warning "`latest` is a moving reference"

    `latest` is overwritten on every push to `develop` and points at different
    bytes afterwards. For anything that has to be reproducible — deployments,
    rollbacks, incident analysis — you need a reference that stays put. Since
    #987 the Helm chart therefore no longer uses a moving tag but an immutable
    digest: [Deployment and rollback](#deployment-and-rollback).

    How expensive the alternative is has been measured, not asserted: with
    `pullPolicy: IfNotPresent` — exactly what the chart sets — a node keeps
    serving **the old image** after a `rollout restart`, even though the
    registry has long been serving different bytes under the same tag.
    Kubernetes only forces `Always` for a `:latest` reference while
    `imagePullPolicy` is *unset*; an explicitly set `IfNotPresent` wins. That is
    how the `inference-service` served an image without the `/pest/*` routes for
    weeks.

### What secures each artifact

Every artifact class this project ships needs a named stage that secures it —
otherwise a gap only becomes visible once it is exploited. The matrix below
answers the question "what exactly does what guarantee?" and is maintained
alongside pipeline changes.

| Artifact class | Securing stage | Guarantees |
|---|---|---|
| Container images (8) | `build-*` in `docker-publish.yml` | built-from-source, integrity (digest), provenance (signed) |
| Helm chart (OCI) | `publish-helm-charts` | built-from-source, integrity (digest), provenance (signed) |
| `openapi.json` (release asset) | `openapi-asset` in `release-publish.yml` | built-from-source, attachment verified after upload |
| `docker-compose-<version>.yml`, `.env.example-<version>` | `update-release-assets` | built-from-source |
| Python dependencies | `pip-audit`, `pip-licenses`, `lock-staleness` in `backend.yml` | policy-cleared (CVE, licence, lock integrity) |

**Known gaps** — deliberately open, not overlooked:

- The three release assets carry **no** provenance. GitHub-hosted release files
  have no verification path equivalent to the registry attestation.
- JavaScript dependencies have no dedicated policy stage yet; Trivy covers them
  only at `CRITICAL` severity.

#### Verifying provenance

Images and the chart carry platform-generated, signed build provenance
(`actions/attest-build-provenance`). Verify before deploying:

```bash
gh attestation verify \
  oci://ghcr.io/nolte/kamerplanter-backend:1.2.0 \
  --repo nolte/kamerplanter
```

What it says and what it does not: provenance establishes **origin** — which
commit, which workflow run, which pinned inputs. It is **not** a statement that
an artifact is secure. Security findings remain the concern of the supply-chain
stages.

### Helm chart

The Helm chart for Kamerplanter lives under `helm/kamerplanter/` and is pushed as an OCI artifact:

```
oci://ghcr.io/nolte/charts/kamerplanter
```

On a release tag, `version` and `appVersion` in `Chart.yaml` are automatically set to the release version before the chart is packaged. On any other ref that rewrite does **not** apply — whatever version the tree carries is what gets packaged, and `develop` has its own channel for that (see [Two channels](#two-channels)). At the same time `scripts/ci/pin_chart_image_digests.sh` pins every Kamerplanter image in `values.yaml` to `<version>@sha256:<digest>` — addressed by YAML path rather than by text-replacing the literal `tag: latest`. The same run then re-reads the file and aborts the release if any Kamerplanter image survived the substitution.

The digest is resolved from the registry rather than handed over from the build jobs. That also proves `<image>:<version>` exists at all — which is why `publish-helm-charts` has been ordered behind the image builds via `needs:` since #987. And it is the difference between "immutable" and "immutable by convention": a version tag can be re-pushed, a digest cannot.

!!! info "Why not just the version?"

    Until #987 this step pinned the bare version tag. That was better than the
    `:latest` the develop tree carried, but a tag remains a reference to a
    *name*: re-run the publish workflow for an existing tag and the same name
    points at different bytes, with no way for a consumer to notice.

#### Two channels: `develop` and release {#two-channels}

The same OCI address carries two kinds of tag, and they mean different things:

| Channel | Version in the tree | Published OCI tag | Lifetime |
|---------|---------------------|-------------------|----------|
| `develop` | a pre-release with the `-dev` suffix, currently `0.2.1-dev` | `charts/kamerplanter:0.2.1-dev` | overwritten by **every** `helm/` merge |
| Release | bare version, set from the tag | `charts/kamerplanter:0.1.0` | belongs to exactly one release and is never re-pushed — with one measured exception, see below |

<!-- Source: helm/kamerplanter/Chart.yaml, scripts/check_chart_develop_version.py, scripts/ci/determine_chart_version.sh -->

Two things the table does not say, and that are easy to read wrongly:

- **Only the `dev` identifier is enforced on the `-dev` value, not the number in
  front of it.** `0.2.1-dev` names the intended next release, but it is not a
  promise: once `v0.2.1` ships, `0.2.1-dev` sorts *below* the release, and no
  schedule bumps the value. Nor does it need to — the collision stays impossible
  for any `-dev` number, which is exactly why the check demands nothing stronger.
- **The example tag in the release row is `0.1.0`, not `0.2.0`.** `0.1.0` still
  carries its release timestamp in the manifest (`created` 2026-08-06 at
  13:38:04 UTC, 15 seconds after `v0.1.0` was published), whereas `0.2.0`
  carries that of a `develop` build. `0.2.0` is therefore the one release tag
  the "Lifetime" column does not hold for — the incident below, unrepaired and
  hence not an example of the rule.
  <!-- #1222 -->

The two channels are **disjoint**, and that is enforced at both ends — as a
check, not as a convention:

- `scripts/check_chart_develop_version.py` runs as a hook in the required
  `static` lane and rejects any chart version in the tree whose first
  pre-release identifier is not exactly `dev`. The `develop` tree therefore
  cannot carry a version a release would ever publish.
- `scripts/ci/determine_chart_version.sh` rejects the converse: a release tag
  carrying the `dev` pre-release identifier, before anything is packaged or
  pushed. `v0.3.0-dev` is not a valid release tag. `v0.3.0-rc1` and
  `v0.3.0-beta.1` stay legal — they cannot collide with the `develop` channel.

!!! danger "No deployment points at the `-dev` channel"

    The `-dev` tag is overwritten with different bytes by every `helm/` merge
    into `develop`. That is its purpose, not a defect. A `targetRevision`, a
    `--version` or an `image.tag` pointing at it is therefore not a fixed state:
    the deployed content changes without anything changing in the GitOps
    repository — and nobody sees a diff. Anchor only a bare release version or
    the manifest digest.

    Why this separation exists, measured: until 2026-08-18 the `develop` tree
    carried version `0.2.0` — the version of a *published* release. The chart
    tag `charts/kamerplanter:0.2.0` was published on 2026-08-13 with release
    `v0.2.0` and overwritten from `develop` five days later, with different
    content under the same version reference. No consumer could notice; it only
    became visible by comparing the `org.opencontainers.image.created` timestamp
    on the OCI manifest with the release publication date.
    <!-- #1222 -->

```bash
# Pull the chart directly — always a published version, never a -dev one
helm pull oci://ghcr.io/nolte/charts/kamerplanter --version 1.2.0
```

### Layer caching

The pre-merge image builds (`docker-lint-build.yml`) and the E2E stack use the GitHub Actions cache (`type=gha`) for Docker layers. This significantly speeds up subsequent builds when only a few layers change.

The published images (`docker-publish.yml`) and the release run's own jobs (`release-publish.yml`) use **no** Actions cache; they build cold. The reason: a cache entry in `develop`'s scope can be written by any code that runs in a run on `develop`, and every ref reads that scope. A published image shouldn't be assembled from layers such code could have planted. The guard `scripts/check_untrusted_checkout_permissions.py` therefore refuses a cache in every job that can publish something (write access to `contents`, `packages`, `attestations`, `id-token`, `deployments` or `pages`). It can't read reusable workflows (`uses:` at job level, such as the release's publishing job); whether they restore a cache hasn't been checked.

Every image build definition in `docker-lint-build.yml` gets its **own BuildKit cache scope** (`scope=<name>`, identical for reading and writing). A build with the same definition as an E2E service (same context, same Dockerfile, no `target:`) uses that service's scope: `e2e-backend` for the backend, `e2e-frontend` for the frontend. The guard `test_docker_build_cache_scopes.py` enforces this in the required check `Write-route and tree guards`.

The reason: without `scope=`, all jobs write to the gha default scope `buildkit`, and every export replaces the previous index – the jobs overwrite each other's cache. In addition, caches from pull requests are readable only by their own ref. The E2E stack also writes its scopes on `develop`; a build that shares the scope benefits from those entries. A wrong scope costs at most a cache miss, never a wrong image.

---

## Skaffold Verify (`skaffold-verify.yml`)

This workflow runs on pull requests to `develop` when `skaffold.yaml`, Helm files, or Dockerfiles are changed. It ensures the local development environment remains functional.

### What is checked

1. **`helm dependency build`** — downloads chart dependencies (bjw-s common chart, valkey)
2. **`helm lint`** — checks the Helm chart for syntax errors using dev values
3. **`helm template`** — renders all Kubernetes manifests and validates the templating logic
4. **`skaffold diagnose`** — validates the Skaffold configuration
5. **`skaffold render`** — generates rendered manifests and uploads them as an artifact

The workflow builds no images: it only installs the `skaffold` binary and checks that the configuration and the chart fit together. Whether the Dockerfiles' `dev` stages build shows on your first `skaffold dev` run.

!!! note "Skaffold is for local development only"
    Skaffold is used exclusively for the local development environment (Kind cluster). Production deployments do not go through Skaffold — they use the `docker-publish` workflow in combination with the Helm chart.

---

## Measured inputs of the path filters (`lane-inputs.yml`) {#lane-inputs}

Many workflows only run when a pull request changes certain paths. Such a path filter is a claim: "a change outside these paths cannot change this job's result." Whether that holds depends on which files the job actually **reads** — not on which paths the workflow mentions.

That is why `.github/lane-inputs/` holds one manifest per filtered job with its measured read set. The guard `src/backend/tests/unit/guards/test_lane_filters_cover_measured_inputs.py` holds every path filter against that set: if a job reads a file its filter does not select, the guard fails. The fix is to widen the **filter**. Only a file that genuinely does not affect the job's result, or that another unfiltered required job checks anyway, goes under `accepted_gaps` with a specific reason (with `covered_by` when another job stands in — the guard then checks that this job reads the file according to its own manifest).

### What the workflow does

The workflow `lane-inputs.yml` measures the read sets where the jobs themselves run — on a GitHub runner:

1. **plan** reads every manifest and emits one matrix entry per manifest. There is no second list of jobs.
2. **record** re-runs the commands recorded in the manifest under `strace` and writes a fresh manifest. The real job's environment is derived from its workflow (for example a `.venv/bin` added via `$GITHUB_PATH`). If a tool is missing or a command fails, no shorter manifest is written — the entry fails instead.
3. **compare** compares the committed manifests with the measurement (read set, job hash, status, commands) and fails on any difference.
4. **guard** runs the guard's rules that hold committed manifests against the live workflows — once against the state on `develop`, once with the fresh measurement laid over it.
5. **propose** opens a bot pull request on the branch `bot/lane-inputs-refresh` when there is a difference; it contains exactly the measurement. If the guard is green with the measurement, it carries the `automerge` label and merges once the required checks are green. Without a difference it opens nothing and closes a bot pull request that is still open.

It runs weekly on `develop` and on demand, **not** on pull requests. A pull request that changes a workflow job or the inputs of a filtered job therefore needs no measurement: the rules that would need one run in no pull-request check. The next run on `develop` shows the difference, and the bot pull request fixes it. The workflow and the rules that need a measurement are **not required** (advisory): they show a difference almost every week. The guard's rules that need no measurement run in the required check `Write-route and tree guards` since 2026-11-22 — promoted on their measured history (NFR-018 §4.3, #1683).

!!! note "Why the weekly run can turn red without anyone's mistake"
    Many jobs list directories. When a file is added there, the job's read set grows — the committed manifest is then stale although nobody did anything wrong. Surfacing exactly that is what the weekly run is for; the bot pull request then brings the manifests back to the measured state.

### When the bot pull request does not merge on its own

`reads:` is never edited by hand. If the bot pull request carries no `automerge`, the measurement alone is not enough: the job reads a path its filter does not select. Widen the path filter in the workflow on the bot branch — or give the gap a reason under `accepted_gaps`. The bot pull request's body names the paths. If that changes the job definition (not just the filter patterns, which are not part of the job hash), start a new run afterwards:

```bash
gh workflow run lane-inputs.yml --ref develop
```

To run the guard with these rules locally (from `src/backend`):

```bash
python -m pytest -q tests/unit/guards/test_lane_filters_cover_measured_inputs.py tests/unit/test_lane_inputs_recorder.py --lane-inputs-drift -m lane_inputs_drift
```

A run on any branch other than `develop` measures that branch and only reports what it would propose; it opens no pull request.

---

## Capability reach audit (`reach-audit.yml`) {#reach-audit}

The reach audit asks of every declared capability whether it really reaches what it promises: it runs the approved probes in `project/reach-probes/` and reports each capability as *reached*, *partially reached*, *not reached* or *not probed*. The **T2** probes need the full stack with seeded data (a Docker Compose stack plus the reranker image build). This workflow runs them on a GitHub runner so you do not have to start that stack on your machine.

The workflow is **advisory**: it runs weekly and on demand, never on pull requests, and it is not a required check.

### Run it

```bash
gh workflow run reach-audit.yml                       # T0, T1 and T2
gh workflow run reach-audit.yml -f include_t2=false   # T0 and T1 only
```

A cold run builds two images (the backend stack and the reranker with its model download) and can take well over an hour; a warm run takes about 15 minutes.

### What the result means

The job writes the report `.audits/capability-reach/<date>.md` and uploads it as the artifact `capability-reach-report`; the job summary lists what needs attention.

- **The job is red** when a probe measured *not reached*, when an environment (stack, seed, reranker) did not come up, when a probe was *weakened* or is invalid, or when the runner itself failed.
- **The job stays green and lists a warning** for a *stale* probe (its declaration changed after the probe was derived), for a capability no probe could be built for (*not constructible*) and for *partially reached*. These are coverage gaps, not defects. A stale probe is not edited: you re-confirm or re-derive it with the `capability-reach-audit` skill.

The headline of the report counts the entries that were **not probed**. Read that number first: it says how much of the declared surface the audit did not measure.

!!! note "The runner is not part of this repository"
    `reach_audit.py` comes from `nolte/claude-shared`, checked out at one pinned commit inside the workflow. Moving the pin is a deliberate one-line change in `reach-audit.yml`.

---

## Release Process

A release is the step that turns a state on `develop` into a delivered version. It does **not** start on its own: a human triggers it, and everything after that is automatic.

!!! danger "A draft is not a delivery"

    `release-drafter.yml` runs on **every** push to `develop` and keeps a
    release draft current. `release-publish.yml`, by contrast, runs **only** via
    `workflow_dispatch`. The most visible release artifact in the repository is
    therefore permanently a *draft* — it carries a version number, lists the
    changes and reads like a finished release, but it has no Git tag, is not
    retrievable as a release through the API, and sits on no delivery path. As
    long as nobody publishes it, not a single commit is delivered.

    That exact situation has been measured: a draft `v0.2.1` had existed since
    2026-08-13; a fix was merged to `develop` on 08-14; on 08-16 the instance
    was still running the state from before it. The newest *published* release
    was `v0.2.0` the whole time. Since then this is observed by
    [`release-lag.yml`](#checks-delivery-chain).

    Was the draft held back on purpose? No — that question is now answered on
    the record. The alert `release-lag.yml` raises (#1229) fired on 2026-08-19;
    `v0.2.1` was published the same day, and #1229 auto-closed on 2026-08-20
    once the check went green again. That was an **omission in the process**,
    not a deliberate hold.
    <!-- #1210 -->

### Step 1: Prepare release draft (automatic)

The `release-drafter` workflow automatically updates a release draft on every push to `develop` with the changes since the last tag. It also proposes the next version number.

### Step 2: Publish the release (manual — the one hands-on step)

A maintainer starts `release-publish.yml` by hand: **Actions → Release Publish → Run workflow**, with the tag of the open draft. Sensibly with `dry_run: true` first — that validates without flipping the draft.

```bash
# Equivalent via the CLI
gh workflow run release-publish.yml -f tag=v1.2.0 -f dry_run=true
gh workflow run release-publish.yml -f tag=v1.2.0
```

Publishing is the moment the Git tag comes into existence in the first place — a draft has none.

### Step 3: What hangs off the published release (automatic)

The resulting `v*` tag triggers `docker-publish.yml`: all images and the Helm chart are built with the release version number, and `scripts/ci/pin_chart_image_digests.sh` pins every Kamerplanter image in the chart values to `<version>@sha256:<digest>`.

In parallel, the "release published" event starts two more workflows:

**`release-cd-deliver-docs.yml`** — deploys the MkDocs documentation to GitHub Pages via a reusable workflow from `nolte/gh-plumbing`.

**`release-cd-refresh-master.yml`** — updates the `main` branch to the state of the new release tag. `main` therefore always points to the last published stable state.

### Step 4: Release assets (automatic)

The `update-release-assets` job in the `docker-publish` workflow attaches the following files to the release:

- `docker-compose-1.2.0.yml` — versioned Docker Compose file for self-hosting
- `.env.example-1.2.0` — environment variable template
- Container image references and Helm pull command in the release notes

### Release flow summary

<!-- diagram-source: measured against .github/workflows/release-publish.yml (workflow_dispatch only), release-drafter.yml, docker-publish.yml (tags: v*), release-cd-*.yml -->
```mermaid
sequenceDiagram
    participant Dev as Maintainer
    participant GH as GitHub
    participant GHCR as ghcr.io

    Note over GH: release-drafter keeps a draft<br/>continuously up to date
    Dev->>GH: run release-publish.yml (tag=v1.2.0) — manual
    GH->>GH: draft = published, Git tag v1.2.0 comes into existence
    GH->>GH: docker-publish.yml starts (trigger: v* tag)
    GH->>GHCR: push backend image :1.2.0
    GH->>GHCR: push frontend image :1.2.0
    GH->>GHCR: push Helm chart :1.2.0 (images pinned by digest)
    GH->>GH: attach release assets
    GH->>GH: deploy MkDocs docs
    GH->>GH: update main branch
```

---

## Deployment and rollback

A cluster does **not** learn about a new version because a tag was moved. The **published** chart references every Kamerplanter image by an immutable digest that the release job writes in at packaging time:

```yaml
image:
  repository: ghcr.io/nolte/kamerplanter-backend
  tag: 0.2.1@sha256:af9bec…    # (1)!
  pullPolicy: IfNotPresent      # (2)!
```

1. What matters is the part **after** the `@`. The digest is content-addressed and cannot move. The version in front of it is not a moving reference but a label — nothing resolves it. In the repository this field reads `tag: latest`: `scripts/ci/pin_chart_image_digests.sh` rewrites every Kamerplanter reference to `<version>@sha256:<digest>` at release time, and `scripts/check_chart_image_digests.py` proves in the same job that none escaped. The `develop` tree with `latest` is therefore explicitly not a deploy channel (see [Two channels](#two-channels)).
2. Deliberately stays `IfNotPresent`. A digest is content-addressed: an image already on the node **is** the requested one, so a re-pull could only confirm it. `Always` would make every pod start depend on GHCR being reachable and would gain nothing. With a moving `latest` the same value would be a trap — one more reason the tree is not rolled out.

### How a new version reaches production {#how-a-new-version-reaches-production}

The production instance rolls out **release versions only**. That is an operating decision, not merely the accidental current state: the ArgoCD `Application` anchors the chart at a published chart version, not at a branch.

```mermaid
graph TD
    A[1. Merge to develop] --> B[2. docker-publish<br/>images to GHCR, tag latest]
    B -.pre-stage, does not reach production.-> C
    C[3. Maintainer publishes a release<br/>MANUAL] --> D[4. docker-publish pins<br/>chart images to version + digest]
    D --> E[5. Raise targetRevision in the GitOps repo<br/>to the new chart version — MANUAL]
    E --> F[6. ArgoCD syncs, pods roll]
```

Spelled out, that is six hops, each owned by a different actor:

1. **Merge to `develop`** — the commit that changes the code. A human.
2. **`docker-publish.yml`** builds the images and pushes them to GHCR, where
   `:latest` moves on. This is the **pre-stage**: it makes the build available
   but **does not reach production** — nothing in
   `helm/kamerplanter/values.yaml` on `develop` changes because of it. (Until
   2026-09-10 Renovate wrote the new digests to `develop` here via a pull
   request; that fed no deployment and the PR was rebased by every publish
   without ever merging.)
3. **A maintainer cuts a release** — by hand, via `release-publish.yml`. **The
   first manual hop.** If it does not happen, nothing from steps 1 and 2 is
   delivered, no matter how long ago it was.
4. **`docker-publish.yml`** runs on the resulting `v*` tag and, via
   `scripts/ci/pin_chart_image_digests.sh`, pins every Kamerplanter image in the
   chart values to `<version>@sha256:<digest>`.
5. **`targetRevision` in the GitOps repository is raised to the new chart version** — also
   by hand, in `nolte/k8s-home-lab`, that is **outside this repository**. **The
   second manual hop**, and the only one no workflow in this repository can even
   see.
6. **ArgoCD** syncs the new state. The pods roll because the pod spec changed —
   not because someone triggered a restart.

!!! warning "Two of the six hops are done by a human"

    Hop 3 (publish the release) and hop 5 (raise `targetRevision`) are not
    automation. Both are a maintainer's hands-on steps, both can be forgotten,
    and from the outside both look like nothing — there is no red run, no open
    pull request, no missing artifact. A merged fix is therefore **not a
    delivered fix**.

    How far apart these can drift is measurable: from 2026-08-13 19:41 UTC to
    2026-08-16 15:33 UTC, the production `Application` anchored the chart at
    `v0.1.0` (published 08-06), while the newest published release was already
    `v0.2.0` (published 08-13).

The deploy itself is therefore a **commit** — in the GitOps repository — not an operation on the cluster. That the digests in the published chart are present and well-formed is enforced by `scripts/check_chart_image_digests.py` right after pinning in the release job; which version the instance actually runs is answered only by the instance itself (see [Checks along the delivery chain](#checks-delivery-chain)).

### Rollback

A rollback is a commit in the **GitOps repository**: set `targetRevision` back to a previous chart version.

```yaml
- path: .
  repoURL: oci://ghcr.io/nolte/charts/kamerplanter
  targetRevision: 0.1.0   # instead of 0.2.1
```

!!! warning "Not every published version number is safe to roll back to"

    `0.2.0` looks like the obvious predecessor of `0.2.1` but is not — see
    [ArgoCD — Never point `targetRevision` at the `-dev` channel](argocd.md#basic-application)
    for the one release tag where that assumption failed. `0.1.0` is used
    above because it still carries its original release timestamp; when in
    doubt, pin the manifest digest instead of a bare version number.

!!! warning "No rollback below a migration that retired an index"

    An older backend image re-creates, at startup, the unique indexes a later
    migration dropped; the migration never runs again. Which versions are
    therefore no rollback target is listed in the
    [changelog](../changelog/unreleased.md) under "Operations (rollback)".

ArgoCD pulls the older chart version — together with the digests that version pins — and the pods roll back. Verify the result **in the running pod**, not in the values file and not from a controller status:

```bash
kubectl get pod -n kamerplanter -l app.kubernetes.io/name=backend \
  -o jsonpath='{range .items[*]}{.metadata.name}{"  "}{.status.containerStatuses[0].imageID}{"\n"}{end}'
```

`imageID` names the digest the kubelet actually started. It has to match the one the chart values pin under the tag you rolled back to.

!!! danger "Do not edit the running cluster"

    `syncPolicy.automated.selfHeal: true` undoes any `kubectl edit` or
    `kubectl set image` within minutes. A rollback that is not in Git is not a
    rollback, it is a delay.

!!! warning "What a hotfix really costs"

    A hotfix is live only once both manual hops are done: publish the release
    **and** raise `targetRevision`. A merged pull request on its own moves
    nothing in production — not even when `develop` has long been green and the
    registry holds the new bytes. The previous route (`workflow_dispatch` +
    `kubectl rollout restart`) is no shortcut: as measured above, it never
    reliably pulled a new image in the first place.

### Production: the `Application` lives in the GitOps repository

The ArgoCD `Application` for the Talos cluster is **not** in this repository but in `k8s-home-lab` (`src/applications/kamerplanter/deploy/argocd/application.yaml`). It pulls the published chart from the registry:

```yaml
- path: .                                              # (1)!
  repoURL: oci://ghcr.io/nolte/charts/kamerplanter
  targetRevision: 0.2.1                                # (2)!
```

1. The OCI artifact, not a directory in the Git tree. `path: .` is the artifact's own root.
2. A **published chart version**, not a branch — the release version without the leading `v`, so release `v0.2.1` is chart `0.2.1`. Only a published release can stand here, and nobody raises this value automatically.

!!! info "Release versions only — deliberately"

    This instance rolls out **release versions only**. A commit on `develop`
    does not reach it, not even when it touches `helm/kamerplanter/**`: the
    anchor is a published chart version, and — since the checks introduced by
    #1222 closed the one way that assumption had failed — a published version
    does not move because someone merges. Before those checks existed, exactly
    that happened once: `charts/kamerplanter:0.2.0` was overwritten from
    `develop` under the same version reference (see [Two channels](#two-channels)).

    That is the intended state, not a snapshot — with one recorded exception.
    From 2026-08-16 15:33 UTC (`3e53606c8`, the #1210 fix) to 2026-08-21 15:17
    UTC (`405b43a2f`), the `Application` pointed `targetRevision` straight at
    `develop` (`path: helm/kamerplanter`,
    `repoURL: https://github.com/nolte/kamerplanter.git`) instead of at a
    published chart version, to unblock the image-pinning fix described under
    [Invariant: no `image.tag` in the overlay](#invariant-no-image-tag) below.
    For those five days a commit on `develop` **did** reach this instance.
    `405b43a2f` closed the exception and restored the OCI-chart anchor shown
    above.

    The price of the intended state is latency: between "merged" and "running"
    sit the two manual hops from [How a new version reaches
    production](#how-a-new-version-reaches-production). Anyone expecting the
    new state in the cluster right after a merge is looking in the wrong place
    — what runs there is the release `targetRevision` points at, and that can
    be several releases behind.

#### What a release is for {#what-a-release-is-for}

A release is at once the delivery vehicle for this instance **and** the packaging for everyone else. What hangs off it:

| Outcome | For whom |
|---|---|
| The anchor `targetRevision` in the GitOps repository **can** be raised to | the production instance — the hop itself stays a hands-on step |
| Chart package `oci://ghcr.io/nolte/charts/kamerplanter:<version>`, images pinned to `<version>@sha256:<digest>` | self-hosters and other clusters — see [ArgoCD](argocd.md) |
| `docker-compose-<version>.yml`, `.env.example-<version>`, `openapi.json` as release assets | self-hosting without Kubernetes, API clients |
| MkDocs documentation on GitHub Pages (`release-cd-deliver-docs.yml`) | readers of this page |
| `main` moved to the release state (`release-cd-refresh-master.yml`) | anyone who needs a stable reference branch |

#### Invariant: no `image.tag` in the overlay {#invariant-no-image-tag}

**An overlay configuring this instance carries no per-controller `image.tag` overrides.** That is not a recommendation but the condition under which the digest pin holds at all.

The division of labour is: `targetRevision` picks the **chart version**, the chart picks the **bytes**. An `image.tag` in the overlay breaks the second half.

!!! danger "The invariant holds under a chart version too"

    The digest pin is not a property of the branch but of the chart:
    `scripts/ci/pin_chart_image_digests.sh` writes the digests **into** the
    chart values before the release chart is packaged. An `image.tag` override
    beats that default — regardless of whether `targetRevision` points at a
    branch, a release tag, or a published chart version. It replaces the digest with a moving reference,
    and `pullPolicy: IfNotPresent` then means: "keep whatever is already cached
    on the node". Delivery is back to depending on what one individual node
    happens to have pulled before — and raising `targetRevision` no longer
    achieves anything.

The consequence has been measured twice, not feared:

- In the first incident (tracked internally as ticket 1024) a `rollout restart`
  silently kept an old image; the `inference-service` served a state without the
  `/pest/*` routes for weeks. <!-- #1024 -->
- In the second (tracked internally as ticket 1210) the overlay anchored
  `targetRevision: v0.1.0` with six per-controller `image.tag` overrides set to
  `0.1.0` — images from release `v0.1.0`, published 2026-08-06. The fix from
  #1163 merged into `develop` on 2026-08-14 and could not be part of that
  release. It was fixed on 2026-08-16 at 15:33 UTC by `3e53606c8`, which
  switched `targetRevision` to `develop` and removed every override.
  <!-- #1210 -->

Both times it looked healthy from the outside: registry, chart and controller
status all agreed. Only the running container did not. That is why the proof is
always the look **into the pod**, never into the values file.

The invariant is written out next to the digests it protects — in
[`helm/kamerplanter/values.yaml`](https://github.com/nolte/kamerplanter/blob/develop/helm/kamerplanter/values.yaml)
and in the overlay itself. Change it there, not here.

### Checks along the delivery chain {#checks-delivery-chain}

The six hops fail **independently of one another**. A check over one transition
therefore says nothing about the others:

| Transition | Question | Check |
|---|---|---|
| GHCR → chart pin in the release | Does every Kamerplanter image in the packaged chart carry a digest? | `scripts/check_chart_image_digests.py` in the release job, right after pinning |
| `develop` → published release | Does `develop` carry commits no published release contains — and for how long? | `release-lag.yml`, daily at 09:00 UTC |
| Release → `targetRevision` in the GitOps repo | Does the instance point at the new release? | **none** — the value lives in another repository |
| Chart pin → running pod | Does the pod run the bytes the chart names? | **no automation** — by hand, see [Frequently Asked Questions](#frequently-asked-questions) |

!!! danger "One green check does not imply the next"

    When the second incident surfaced, the daily digest check of the time
    (`chart-image-digest-freshness.yml`, until 2026-09-10) was green — entirely
    correctly: the chart pin *was* current. That is exactly what made the
    divergence invisible, because the only check that existed measured the hop
    that worked. <!-- #1210 -->

#### What `release-lag.yml` does — and what it does not

The job compares the state of `develop` against the newest **published** release daily at 09:00 UTC. A draft explicitly does not count; it is even named in the alert, because a draft is precisely what creates the impression that something has been delivered. Reporting goes into a single, deduplicated issue labelled `release-lag`. The measurement report `release-lag-report.json` exists only in the runner's workspace and is not uploaded as an artifact — it gates the issue step: if it is missing, the measurement was undetermined, the run goes red, and no issue is opened.

| Setting | Default | Meaning |
|---|---|---|
| `RELEASE_LAG_THRESHOLD_DAYS` | `3` | Grace window. An alert is raised only once the **oldest** un-released commit is at least this old. |
| `RELEASE_LAG_BASE_BRANCH` | `develop` | The branch whose lag is measured. |

**`RELEASE_LAG_THRESHOLD_DAYS` is a cadence policy, not an unexplained grace
window.** The expectation for this repository is: a merged fix should be
delivered within **3 days** at the latest — published **and** with the
production instance's `targetRevision` raised, the two manual hops from [How a
new version reaches production](#how-a-new-version-reaches-production). The
setting enforces only the **first** half of that cadence: it reports once the
oldest un-released commit has exceeded the 3 days, i.e. once publishing is
late. It has no way to check the second half — see the "A release does not
prove the cluster took it" box below, which covers exactly that gap.
<!-- #1210 -->

It is a scheduled job and not a pull-request gate because the lag grows **with no commit at all**: it increases with every hour nobody publishes, and it shrinks the moment somebody does. Neither of those events is a push.

!!! warning "With the shipped default the job would not have reported the incident in time"

    That is calculated, not estimated. The oldest un-released commit had been
    created on 2026-08-13 at 21:26 UTC; when somebody hit the same bug again on
    08-16 at 12:00 UTC it was 2.6 days old — below the 3-day threshold. The
    first run that would have raised an alert was the one on 08-17 at 09:00 UTC,
    a good day after the incident.

    The threshold is a deliberate compromise: a tighter window reports ordinary
    weekend development as lag. It can be measured without a code change — via
    the `threshold_days` input when starting the workflow manually. <!-- #1210 -->

!!! danger "A release does not prove the cluster took it"

    `release-lag.yml` measures the repository side only. It sees that a release
    *exists* — not that `targetRevision` was raised to it, and certainly not
    which bytes a pod is running. Hop 5 lives in `nolte/k8s-home-lab` and is out
    of reach for every workflow in this repository. That gap is open and must
    not be read as closed.

---

## Pulling GHCR packages

All images are publicly readable. For local testing:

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

=== "Helm chart"

    ```bash
    helm pull oci://ghcr.io/nolte/charts/kamerplanter --version 1.2.0
    helm install kamerplanter oci://ghcr.io/nolte/charts/kamerplanter --version 1.2.0
    ```

---

## Frequently Asked Questions

??? question "Why does the backend CI fail even though tests pass locally?"
    Check which Python version you are using (`python --version`). The CI tests the backend with `python-version: '3.15'` — both the floor from `requires-python` and the version the backend image runs. `side-services.yml` tests the knowledge service on 3.15 as well; the inference, embedding and reranker services stay on 3.14 until onnxruntime publishes wheels for 3.15. Differing Python versions can lead to different behavior. Also check that all dependencies are installed with `uv sync --locked --extra dev`.

??? question "Why is no new image built even though I pushed to develop?"
    Path filtering in `docker-publish.yml` ensures that only actually affected components are built. If you only changed a spec file, for example, no image will be built. On `v*` tags, filtering is bypassed.

??? question "How do I update the Helm chart manually?"
    You can trigger `docker-publish.yml` manually via `workflow_dispatch`. Navigate in GitHub to **Actions → Build & Publish Container Images → Run workflow**.

??? question "When is main updated?"
    `main` is updated exclusively and automatically by `release-cd-refresh-master.yml` after a published release. Direct pushes to `main` are not intended.

??? question "How do I see which image version is currently running?"

    Ask the instance itself:

    ```bash
    curl -s https://your-instance.example.com/api/health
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

    `build_revision` is the full 40-character Git commit of the running build —
    the identifier you hold against `git log` to see whether a particular fix is
    in there.

    !!! info "Operator configuration only: `build_revision`"

        The field is **off by default** and appears only when the instance runs
        with `HEALTH_EXPOSE_BUILD_REVISION=true`. The reason: `/api/health` is
        unauthenticated. What is sensitive is not the commit hash — the
        repository is public anyway — but the mapping *this host runs that
        commit*, because it yields the exact lag behind `develop` and with it
        the list of fixes this instance is missing. Details under [Environment
        Variables — Health endpoint](../reference/environment-variables.md#health-endpoint).

        For a production instance whose delivery state needs to be auditable
        from outside, `HEALTH_EXPOSE_BUILD_REVISION=true` is therefore the
        **recommended** setting — the trade-off above still stands, it just
        tips towards auditability once an incident like #1210 shows what the
        alternative costs: without the field, "is the fix live yet?" can only
        be answered with `kubectl` access to the cluster.

        **Since #1236 the chart sets the variable itself.**
        `helm/kamerplanter/values.yaml` carries `HEALTH_EXPOSE_BUILD_REVISION:
        "true"` as a chart default. An earlier version of this paragraph claimed
        the variable "would need to be set in the GitOps overlay, not in this
        repository" — that was wrong: production deploys exactly this chart
        (ArgoCD `targetRevision` against
        `oci://ghcr.io/nolte/charts/kamerplanter`), and Helm merges the
        operator's `valuesObject` env map **into** the chart's rather than
        replacing it. Verified by rendering the published chart 0.2.1 with the
        production `Application`'s own `valuesObject`: the chart default and
        every operator override both survive. So an instance from a chart
        release **after 2026-09-01** answers on its own; older releases,
        docker-compose installations and explicit overrides still need the
        variable set.

        An operator who does *not* want to disclose overrides the value in their
        own values — and should then stop running
        `scripts/ci/check_deployed_build.py` against that instance, because
        "not disclosed" is deliberately a loud *undetermined* there, never a
        clean result.
        <!-- #1210, #1236 -->

    The answer has **three distinguishable states**, and the distinction
    carries:

    | Response | Meaning |
    |---|---|
    | The key is **absent** entirely | The instance was deliberately configured this way. Nothing is broken — it simply does not answer. |
    | `"unknown"` | The instance *is willing* to answer, but no revision was baked in (development image, unstamped build). |
    | A 40-character hexadecimal value | The real answer. |

    Before it is reported, the value is checked against the pattern
    `^[0-9a-f]{7,40}$` (after stripping whitespace, so a YAML-folded or
    shell-quoted value survives). Anything that does not match becomes
    `"unknown"` — never a fabricated or derived value.

    !!! warning "`build_revision` is an operational signal, not an attestation"

        Whoever compromised the deployment can make the instance report any hash
        they like. The load-bearing proof remains `gh attestation verify`
        together with the digest the pod actually runs:

        ```bash
        kubectl get pod -n kamerplanter -l app.kubernetes.io/name=backend \
          -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID}{"\n"}{end}'
        ```

        `imageID` names the digest the kubelet started — the one statement that
        depends on neither the values file nor a controller status.

    !!! note "`version` is not the build identifier"

        `version` is the application and API version (the same one that appears
        under `info.version` in the OpenAPI description). It stays the same
        across many builds and does not answer the question "which bytes are
        running here?".

    **For an image that is not currently running.** The
    `org.opencontainers.image.*` labels are embedded in every image; `docker
    inspect <image>` reads them, and the GHCR package tab on GitHub shows them
    too. That tells you what is *inside* an artifact — not which artifact your
    cluster is running.

??? question "Does calling /api/health count against a rate limit?"

    Yes. `/api/health` is unauthenticated and does real work — depending on the
    configuration, synchronous calls into TimescaleDB and the knowledge service
    — which made it a cheap amplification point into internal services. The
    endpoint is therefore limited per client IP, configurable via
    `RATE_LIMIT_HEALTH` (default `60/minute`).

    The Kubernetes probes are **not** affected: they point at
    `/api/v1/health/live` and `/api/v1/health/ready` and stay unlimited.
    <!-- #1210 -->

??? question "Has my merged fix been delivered yet?"

    Three questions — but they are **not equally weighted**, and they
    sometimes disagree:

    1. **Is there a published release containing the commit?** `gh release list`
       shows drafts as `Draft` — a draft does not count. This is observed
       continuously by `release-lag.yml`.
    2. **Does `targetRevision` in the GitOps repository point at that release?**
       The value lives in `nolte/k8s-home-lab` and is raised by hand.
    3. **Does the pod run the matching bytes?** Via `imageID` and, where
       enabled, `build_revision` — see the question above.

    !!! danger "An `image.tag` override is what makes step 2 unreliable"

        Step 2 is **not** a reliable substitute for step 3. The reason is not
        hypothetical: it is the same override mechanism described under
        [Invariant: no `image.tag` in the overlay](#invariant-no-image-tag).
        Once an overlay carries a per-controller `image.tag` override, the
        running image is decoupled from `targetRevision` — raising the anchor
        no longer guarantees a change in the running bytes, because the
        override, not the chart's own digest pin, decides what gets pulled.

        Both cases documented under [that invariant](#invariant-no-image-tag)
        are instances of exactly this: the stale `rollout restart` (#1024),
        and the six per-controller overrides that anchored the production
        instance on the `v0.1.0` chart and its `0.1.0`-tagged images from
        2026-08-13 19:41 UTC to 2026-08-16 15:33 UTC (#1210) — a state that was
        undone only when a single commit both changed `targetRevision` and
        removed every override, because either change alone would not have
        been enough.

        When step 2 and step 3 disagree, the observation at the pod itself
        **always** wins — `imageID`, `build_revision`, or failing that any
        other field whose introducing commit you know — **never** the
        manifest alone. <!-- #1210 -->

    The order above is not an AND across three checkboxes that all have to
    hold before the fix counts as delivered — it is an escalation ladder:
    step 3 beats step 2 whenever both are available. The full chain is under
    [How a new version reaches production](#how-a-new-version-reaches-production).

??? question "Does commit Y sit inside image X — with no `build_revision` and no cluster access at all?"

    Yes. That is not the same question as "what is running right now?" (see
    above), but it can be answered without setting the flag and without any
    cluster access whatsoever — the registry itself knows the provenance of
    every tag, publicly and without login, because the package is publicly
    readable.

    ```bash
    # 0. Fill in what you want to check.
    IMAGE="nolte/kamerplanter-backend"
    TAG="0.0.23"
    FIX_COMMIT="<fix-commit>"

    # 1. Get an anonymous pull token (the package is public, no login needed)
    TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:${IMAGE}:pull&service=ghcr.io" \
      | jq -r '.token')

    # 2. Fetch the tag's manifest and read the OCI revision annotation.
    #    The index media type must stay in the Accept header: these tags are
    #    multi-arch, the annotation sits on the index, and asking for the image
    #    manifest alone returns a body in which it is null.
    REV=$(curl -s -H "Authorization: Bearer ${TOKEN}" \
         -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json" \
         "https://ghcr.io/v2/${IMAGE}/manifests/${TAG}" \
      | jq -r '.annotations."org.opencontainers.image.revision"')
    echo "${REV}"
    # b40b3ccd8393a612876bdf8c48ad0144f81e32c3

    # 3a. Check whether the fix commit is contained in that revision.
    #     Guard both commits first: `--is-ancestor` exits 128 when *either*
    #     one is unknown locally (shallow clone, missing tag, stale fetch) —
    #     folding that into the `||` branch reports a confident "not
    #     contained" for a question that was never actually answered.
    if ! git cat-file -e "${REV}^{commit}" 2>/dev/null \
       || ! git cat-file -e "${FIX_COMMIT}^{commit}" 2>/dev/null; then
      echo "revision or fix commit not known locally — fetch before concluding anything"
    elif git merge-base --is-ancestor "${FIX_COMMIT}" "${REV}"; then
      echo "contained"
    else
      echo "not contained"
    fi

    # 3b. Alternative: list every tag carrying the fix commit
    git tag --contains "${FIX_COMMIT}"
    ```

    Set `IMAGE`, `TAG`, and `FIX_COMMIT` in step 0 to the values you want to
    check — every later step reads them back, nothing is hard-wired further
    down. Both `git` commands run locally against your checkout of the
    repository; if either commit is missing, `git fetch origin <commit>`
    before re-running the check.

    !!! warning "This answers a different question than step 3 of the previous question"

        This chain identifies an **artefact** — it tells you what is inside an
        image sitting somewhere in a registry. It does **not** tell you which
        artefact your cluster is currently running, and it does not replace
        step 3 of "Has my merged fix been delivered yet?". It answers a
        different question: "does commit Y sit inside image X?" rather than
        "is image X currently running?". For the latter, looking into the
        running pod (`imageID`, `build_revision`) remains the only load-bearing
        path. <!-- #1210 -->

---

## See also

- [Kubernetes Deployment](kubernetes.md)
- [Helm Chart Configuration](helm.md)
- [Local Development Setup](../development/local-setup.md)
