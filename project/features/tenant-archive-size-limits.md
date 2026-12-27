---
id: F-15
title: Archivgrößen bis ~500 MiB mit klarer Grenze
status: in_progress
roadmap_item: R-19
sprint: 7
created: 2026-11-17
ended: null
verifies_sprint_value: acceptance-1
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@3f4d5935f
  findings:
    - kind: drift
      target: project/sprints/0007-garten-von-500-mib-exportieren-und-importieren.md
      resolution: revisit-after Sprint 7 ist active oder review
      evidence: "in_progress -> done verlangt alle Kriterien abgehakt, alle Hooks aufgelöst und den Sprint des Features in active oder review (feature/en.md:90); Sprint 7 ist planned und wird erst befördert, wenn er der niedrigste geplante Sprint ist und kein anderer aktiv ist (sprint/en.md:65-67). Ersetzt den Befund des ersten Laufs, der Sprint 6 nannte."
    - kind: drift
      target: project/features/tenant-archive-size-limits.md:365
      resolution: proceed
      evidence: "Die Notizen des ersten Laufs vom 2026-12-10 nennen Sprint 6 als Sprint von F-15 ('zieht als offener Übertrag in Sprint 6', 'wenn Sprint 6 active oder review ist'). Im selben Change als Stand der ersten Runde gekennzeichnet und um den Abschnitt zur zweiten Runde ergänzt."
    - kind: drift
      target: project/sprints/0007-garten-von-500-mib-exportieren-und-importieren.md:6
      resolution: proceed
      evidence: "Der erste Wertsatz von Sprint 7 sagte 'stellen einen Garten wieder her'; acceptance-1 verlangt nur 'der importierte Garten ist danach aktiv' und vergleicht keinen Inhalt; Plattform-Admin, Testinstallation und Handlauf stehen nur im Hook. Im selben Change ist der Wertsatz auf 'exportieren, importieren, danach aktiv' eingeengt."
    - kind: drift
      target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md:129
      resolution: proceed
      evidence: "Die Risiken der Sprint-6-Datei nannten noch den Übertrag F-15, die Bindung des Sprintabschlusses an den Handlauf und einen unbestätigten Wertsatz, im Widerspruch zu den Listen derselben Datei. Im selben Change nachgezogen (sprint-plan)."
    - kind: drift
      target: project/features/tenant-archive-size-limits.md:84
      resolution: proceed
      evidence: "Der Hook zu acceptance-8 nennt 'REQ-056 v1.9'; die Spec steht bei Version 1.18 (REQ-056:11). Unverändert aus dem ersten Lauf; gehört in das offene Review zu acceptance-8."
    - kind: overlap
      target: F-28
      resolution: proceed
      evidence: "site-rain-sensor.md führt als offenen Punkt, ob der Mandanten-Export HA-Entitäts-IDs weglassen soll; kein F-15-Kriterium betrifft REDACTED_FIELDS (tenant_export_engine.py:437). Begründung in den Consistency notes (erster Lauf 2026-12-10)."
    - kind: clean
      target: F-29, F-30, F-31
      resolution: proceed
      evidence: "Kein Treffer für tenant_export, REDACTED_FIELDS, REQ-056, Mandanten-Export, Archiv, F-15 oder values.yaml in den drei Dateien."
---

## Description

Ein Mandanten-Archiv lässt sich heute mit den mitgelieferten Einstellungen nur
bis rund 50 MiB importieren, obwohl die Importgrenze auf 512 MiB steht; größere
Exporte und Importe scheitern mit einem unverständlichen internen Fehler, wenn
`/tmp` oder der Arbeitsspeicher volllaufen. Ein Export kann außerdem größer
werden, als ein Import je annehmen würde.

Nach dieser Änderung kommen Archive bis etwa 500 MiB mit den mitgelieferten
Helm-Werten durch. Ein Export bricht spätestens an der Importgrenze ab und
hält die Lesegrenzen des Imports ein, sodass jedes exportierte Archiv auch
wieder importierbar ist. Was zu groß ist, wird
mit einer Meldung abgelehnt, die die Grenze nennt.

Beim Hochladen prüft das Backend nur noch, was ohne Öffnen des Archivs
feststeht: Berechtigung, Größe, Bestätigung (Step-up), ob der Plan existiert
und ob die genannten E-Mail-Adressen zu aktiven Konten gehören. Das Archiv
selbst prüft ausschließlich der Hintergrundprozess (Worker). Ist es
fehlerhaft, endet der Import als fehlgeschlagen, und die Statusanzeige nennt
den Grund und die betroffenen Einträge. Upload und Zwischendateien liegen auf
Disk, nicht im Arbeitsspeicher von Backend und Worker.

## Acceptance criteria

- [x] **acceptance-1** Mit den mitgelieferten Helm-Werten gelingen Export und anschließender Import eines Archivs von rund 500 MiB mit realistischer Objektzahl (einige Hundert Fotos von je rund 1 MiB; Datensätze unter 128 MiB, entpackt unter 1 GiB, höchstens 1 000 000 Zeilen); der importierte Garten ist danach aktiv, und weder Backend noch Worker werden dabei wegen Speicher- oder Plattenmangels beendet.
- [x] **acceptance-2** Mit den mitgelieferten Werten wird ein Archiv von 100 MiB angenommen und ein Upload über der Importgrenze (512 MiB) mit 413 abgelehnt; die Meldung nennt die Grenze.
- [x] **acceptance-3** Ein Export bricht spätestens an der Importgrenze ab (bzw. am Kontingent + 10 %, falls das kleiner ist) und endet mit dem Grund „zu groß“ — auch bei unbegrenztem Speicherkontingent; der Worker verwendet dabei dieselbe Importgrenze wie das Backend.
- [x] **acceptance-4** Mit den mitgelieferten Werten ist `/tmp` des Workers größer als die Exportgrenze, sodass ein zu großer Export an der Grenze mit „zu groß“ endet, bevor `/tmp` voll ist; meldet das Dateisystem dennoch „kein Platz“, endet der Export ebenfalls mit „zu groß“ statt mit einem internen Fehler.
- [x] **acceptance-5** Die Upload-Antwort lehnt nur noch aus Gründen ab, die ohne Öffnen des Archivs feststehen — darunter fehlende Plattform-Admin-Rolle, Größe, Step-up, unbekannter Plan und eine Zuordnung, die kein aktives Konto oder keine gültige Rolle nennt (zeilengenau) — und speichert dann weder Upload noch Import-Datensatz; jedes andere Archiv wird mit 202 angenommen, auch ein fehlerhaftes.
- [x] **acceptance-6** Scheitert die Hintergrundprüfung eines angenommenen Archivs, endet der Import als fehlgeschlagen, ohne dass ein Garten entsteht; Statusabfrage und Statuskarte nennen den Code und höchstens 200 betroffene Einträge (Bezeichner aus dem Archiv wie Katalog- und Mitgliedsschlüssel oder Objektpfade mit angegebenem Dateityp, nie den Inhalt eines Datensatzes oder einer Datei), und das hochgeladene Archiv ist gelöscht.
- [x] **acceptance-7** Die mitgelieferten Helm-Werte legen `/tmp` von Backend und Worker auf Disk statt in den Arbeitsspeicher, mit Platz für ein Archiv an der Importgrenze; das Speicherlimit des Backends bleibt bei 2 GiB, das des Workers steigt auf 3 GiB (zwei gleichzeitige Importe an der Importgrenze, Betreiberentscheidung 2026-12-05).
- [x] **acceptance-8** Runbook (DE + EN, Abschnitte „Wenn der Import ablehnt“ und „Archivgröße und /tmp“), der Kommentar in `values.yaml` und REQ-056 (§8.3, §8.4 Schritt 6, §13.3, §13.5, §13.6, AK-34, AK-44, AK-46, AK-49) beschreiben die neue Grenze, die Exportregel mit dem neuen Abbruchgrund, die Zahl der Dateien als zweite wirksame Grenze neben der Größe, die Aufteilung in synchrone und asynchrone Prüfung, die Audit-Einträge früher Ablehnungen und die gemeinsam anzuhebenden Ressourcen.
- [x] **acceptance-9** Jedes Archiv, das ein Export als fertig meldet, wird vom Archivleser und der Objektprüfung des Imports derselben Installation angenommen (Messwerte ausgenommen); würde eine ihrer Ablehnungen greifen — etwa eine Zeilen-, Größen- oder Tiefengrenze oder ein `manifest.json` über 1 MiB bei sehr vielen Dateien —, endet der Export als fehlgeschlagen mit dem neuen Grund „nicht importierbar“ (`not_importable`), und die Statusanzeige des Exports nennt die verletzte Grenze.
- [x] **acceptance-10** Lehnt der Upload wegen fehlender Plattform-Admin-Rolle, wegen der Größe oder wegen fehlender, falscher oder gesperrter Bestätigung ab, steht die Ablehnung mit Konto und Grund im Sicherheits-Audit; ausgenommen sind Anfragen, die kein Konto erkennen lassen: unangemeldete Anfragen und solche, die schon die Body-Grenze von Proxy oder Middleware mit 413 abweist.

## Test hooks

- **acceptance-1** — manual only, and mandatory: a `workflow_dispatch` run by the operator against the test installation with the chart's default values exports a synthetic photo-dominated tenant of ~500 MiB with a realistic object count (a few hundred photos of about 1 MiB each; every file a photo contributes to the archive counts as an object) and imports the archive again through the admin page, asserting `completed`, an `active` tenant and no restarted, evicted or OOM-killed pod. Prepared: the step-by-step procedure in the runbook (`docs/de/deployment/tenant-export-import.md`, section "Handlauf mit rund 500 MiB", EN mirror "Manual run with about 500 MiB") — photo generator, upload loop, export, measuring, import, pod checks — and the read-only measuring script `src/backend/scripts/measure_tenant_archive.py` (`uv run python -m scripts.measure_tenant_archive <zip>`: entries, objects, `manifest.json` bytes against its 1 MiB limit, unpacked/document bytes, rows, ratio, longest line, the reader's verdict; pinned by `src/backend/tests/unit/test_measure_tenant_archive.py`). The `workflow_dispatch` workflow itself is not written (`.github/` was outside this lane). Needs a second ArangoDB database, or a source tenant without own species, or the source deleted first. Closes only as `passing`, never as `skipped` (operator decision 2026-11-28). Run by hand on 2026-12-27 against a full-mode test installation of chart 0.6.1 with the shipped values (one override outside the named ones: `REQUIRE_EMAIL_VERIFICATION=false`; reached through a port-forward, no ingress; imported beside the source tenant, which holds no own species): 10 plants, 500 photos; export `completed` in 32 s, archive 508 950 875 bytes (485.4 MiB), 509 entries, `manifest.json` 78 119 bytes, reader `accepted`; import once through the API and once through the admin page (SHA-256 in Chromium), both `completed` in 31 s with an `active` tenant; backend and worker `RESTARTS` 0, no `Evicted`, no `OOMKilled`. The export needed #3387 (0.6.0 ended `not_importable`); the archive download through the frontend nginx was cut off after about 20 MiB and is fixed separately in #3388, the archive was fetched from the backend service for the measurement. Record and operator decision of 2026-12-27: #3140 — passing (manual run; no `workflow_dispatch` workflow exists)
- **acceptance-2** — `src/backend/tests/api/test_tenant_import_body_ceiling.py::TestTheShippedValuesTakeLargeArchives` (the shipped budget leaves the import ceiling at 512 + 1 MiB; 100 MiB passes declared and chunked; a body above the limit answers 413 "Request body exceeds the maximum allowed size of 513 MB.") plus `scripts/ci/assert_chart_contracts.sh` (#3140 block: rendered `UPLOAD_SPOOL_BUDGET_MB` = 565, `expect_archive_sizes`) — passing
- **acceptance-3** — `src/backend/tests/unit/domain/services/test_tenant_export_service.py::TestTheExportStopsAtTheImportLimit` (`test_the_limit_is_the_smaller_of_both`, `test_an_unlimited_quota_still_stops_at_the_import_limit`, `test_a_quota_above_the_import_limit_stops_at_the_import_limit`, `test_the_worker_and_the_backend_compute_the_same_import_limit`); `scripts/ci/assert_chart_contracts.sh` (#3140 block: the worker — and with `dedicatedQueues` the bulk worker — renders the backend's `TENANT_IMPORT_MAX_UPLOAD_MB` and `UPLOAD_SPOOL_BUDGET_MB`, also with a raised bound) — passing
- **acceptance-4** — `scripts/ci/assert_chart_contracts.sh` (#3140 block, `expect_archive_sizes`: worker `/tmp` ≥ concurrency × (import limit + `maxFileSizeMb` + 1) MiB, i.e. the limit plus one written object per concurrent run); `test_tenant_export_service.py::TestTheExportStopsAtTheImportLimit::test_no_space_left_while_the_archive_is_written_is_too_large` (`OSError(ENOSPC)` → `failed`/`too_large`, no archive) and `::test_another_os_error_stays_an_internal_error` — passing
- **acceptance-5** — `test_tenant_export_service.py::TestTheUploadDecidesOnlyWhatNeedsNoArchive` (`test_the_request_never_reads_the_archive_and_takes_a_corrupt_one`: `read_tenant_archive` replaced by a failing spy, a corrupt ZIP is stored and dispatched; `test_each_synchronous_refusal_stores_no_upload_and_no_record` over role, API key, size, missing/wrong/locked step-up, unknown plan, unknown account, invalid role, no object storage; `test_an_unresolvable_mapping_is_refused_row_exact`); `tests/api/test_tenant_export_routes.py::test_a_platform_admins_corrupt_archive_is_accepted_202`; `tests/unit/guards/test_credential_changes_go_through_the_step_up.py` green. F-17 moves plan and mapping to the start route and rewrites these tests — passing
- **acceptance-6** — `test_tenant_export_service.py::TestTheWorkerRefusesWhatTheArchiveHolds` (corrupt archive, 250 missing catalogue entries capped at 200, a mapped key the archive does not hold, entries carry no content; each: `failed`, no tenant founded, upload deleted, `failed:<code>` audited), the adapted `TestTheTargetPlansQuotasAreCheckedBeforeTheWrite`, `TestImportedObjectsAreChecked`, `TestADecompressionBombIsRefusedBeforeItIsParsed`; `src/backend/tests/integration/test_tenant_export_roundtrip.py::test_a_missing_catalogue_entry_fails_the_run_and_writes_nothing` (AK-34 read from the record; CI only); vitest `src/frontend/src/test/components/TenantImportStatusCard.test.tsx` (`names the entries of any failure code …`, `names the reader’s reason for a damaged archive …`) — passing (integration tier: CI)
- **acceptance-7** — `scripts/ci/assert_chart_contracts.sh` (#3140 block): with default values neither the backend's nor the worker's (nor, with `dedicatedQueues`, the bulk worker's) `/tmp` is `medium: Memory`, the backend's `/tmp` exceeds the spool budget, the budget holds one archive at the import limit, the backend's `limits.memory` is `2Gi`, the worker's is `3Gi` and holds `concurrency × (import limit + 700) + 512` MiB (also the bulk worker with `dedicatedQueues`) — passing (run red against the previous values: 13 contracts violated; the memory sum red against 2Gi: 5 contracts violated, 2026-12-05)
- **acceptance-8** — spec diff review + docs build, 2026-12-26 against develop `dfe529137` (REQ-056 as of v1.19, corrected to v1.20 in the same change; the sections date from v1.9 and v1.10, AK-51 was widened in v1.14 to the record check — §8.3, §8.4, §13.3, §13.5, §13.6, AK-34, AK-44, AK-46, AK-49, AK-51 … AK-54; runbook DE/EN; `helm/kamerplanter/values.yaml` tenantExport comment). Every statement on the six topics was held against the code (matrix and corrections under „Review zu acceptance-8 (2026-12-26)“). Docs build: the repository's build (`scripts/docs/gen_catalog.py`, then `mkdocs build`) exits 0 and renders both runbook pages. `mkdocs build --strict` with the repository's configuration exits 1 locally: without the generated catalog pages on three nav entries (`de/skills`, `de/agents`, `de/tags.md`) — on unchanged develop with the identical log —, with them on 45 warnings of the revision-date plugin, all about those untracked generated pages. With the generated pages present and that one plugin disabled the strict build exits 0 without a warning; no warning or anchor note names a changed page in any run — passing (review; strict build green only with the named local deviation)
- **acceptance-9** — `test_tenant_export_service.py::TestAnExportTheImportWouldRefuseIsNotImportable::test_each_refusal_of_the_reader_ends_the_export_not_importable` (one case per refusal: entries, manifest > 1 MiB with 2000 files, `tenant.json` > 1 MiB, depth, unpacked size, document bytes, rows per part, rows in all, compression ratio, line length, JSON values, entry above the object limit, never-imported type; real archives where cheap, the reader's constant otherwise — read when the archive is read), `::test_the_refused_objects_are_named_with_their_stated_type`, `::test_the_run_reads_its_archive_back_with_the_imports_reader`; since #3204 (REQ-056 v1.14) also the import's record and document check, `test_tenant_export_service.py::TestAnExportWithARowTheDataModelRefusesIsNotImportable`; the module-wide autouse fixture `every_completed_export_is_importable` reads every export a test sees completed back through `read_tenant_archive` (default bounds) and `_check_objects` — passing
- **acceptance-10** — `test_tenant_export_service.py::TestEarlyRefusalsAreAudited` (service-level role, size, missing, wrong and locked step-up: `tenant_import_requested`, `refused:<code>`, the account, the hash for the step-up); `tests/api/test_tenant_export_routes.py::test_an_import_by_a_member_who_is_no_platform_admin_is_403` (the route's `require_platform_admin` refusal audited once via `audit_refused_import_caller`, red when the dependency is dropped or declared after the gate), `::test_an_unauthenticated_import_writes_no_audit_entry`, `::test_a_body_above_the_import_ceiling_is_413_before_any_account_is_known` (the documented limit) — passing

## Consistency notes

Manual pass performed by: Claude (Subagent der Planungssitzung vom 2026-11-28, im Auftrag des Betreibers nolte) — betrifft den Abschnitt „Re-run 2026-11-28“; die älteren Läufe stammen vom `feature-consistency-reviewer`.

Geltend sind Beschreibung, Kriterien, Hooks und der jüngste Abschnitt dieser Notizen (seit dem 2026-12-10: „Re-run 2026-12-10, zweiter Lauf (eigener Sprint 7)“; für die Kriterien weiter „Stand nach dem dritten Agentenlauf“). Alle älteren Abschnitte sind Verlauf: Ihre Kriteriennummern, Feature-Zuschnitte und Aussagen geben den Stand ihres Laufs wieder.

**Upload ceiling prior art (proceed).** Established: the import ceiling of
512 MiB (`settings.py:441`, `main.py:427-431`) is clamped at start to
`UPLOAD_SPOOL_BUDGET_MB=52` (`settings.py:1311`, `values.yaml:122-123,926`);
the 413 response naming the size exists (`exceptions.py:1016-1030`) and the
edge already allows 513m (`nginx.conf:84-85`). The real gap of criterion 1 is
the shipped defaults (spool 52, backend/worker tmp 64Mi at
`values.yaml:2410-2428`, memory).

**Runbook prior art (proceed).** Established: the runbook section
"Archivgröße und /tmp" (`docs/de/deployment/tenant-export-import.md:151-164`,
EN mirror) already lists the resources; criterion 5 updates it to the new
defaults.

**Export ceiling vs. import limit (drift, proceed).** Established: the export
stops at effective storage quota + 10 % (`tenant_export_service.py:486-490`),
up to ~2.2 GiB with the default quota, and a worker `/tmp` overflow ends as
`internal_error` (`:503,514-518`). Operator decision 2026-11-17: the export
stops at min(quota + 10 %, import limit), and `TenantExportFailureReason`
(`tenant_export.py:40`) gains `too_large`; REQ-056 §8.3 is amended.

**In-memory verification (prior-art, proceed).** Established: the archive is
held in memory while verified (`tenant_export_engine.py:1000-1003`, up to
1 GiB uncompressed), in the backend request (`tenant_export_service.py:774`)
and again in the worker (`:1006`). Operator decision 2026-11-17: only the
worker verifies (memory limit ~2 GiB); the backend streams the upload to
storage (criterion 4).

**Korrekturen 2026-11-28 zu den Notizen vom 2026-11-17.** Der Grund `too_large` existiert bereits (`tenant_export.py:40`, `tenant_export_service.py:511-513`); „gains `too_large`“ oben ist überholt, offen sind nur die Grenze min(Kontingent + 10 %, Importgrenze) und ENOSPC. Das Speicherlimit des Workers steht bereits auf 2 Gi (`helm/kamerplanter/values.yaml:1662`) und wächst nicht weiter. Verrutschte Anker der Notizen oben: `settings.py:441` und `:1311` sind `src/backend/app/config/settings.py:441` und `:1315`; `main.py:427-431` ist `:431-443`; `nginx.conf:84-85` ist `src/frontend/nginx.conf:98-99`; `values.yaml:2410-2428` ist `:2468-2486`.

### Re-run 2026-11-27

Re-run by `feature-consistency-reviewer@unknown` against develop `cc8531492`. Triggers: develop moved on since 2026-11-17 (F-19, F-20 and F-12 landed) and the operator decisions of 2026-11-27. The frontmatter holds the six findings of this run; the four findings of 2026-11-17 (`feature-consistency-reviewer@1004fe514`) are listed below with their fate. No test was run; every statement comes from reading code and specs. Line references into this file are those of `cc8531492`, before this section was added. The reviewer codes a contradiction as `drift` and "adjust" / "block" as `revisit-after <event>`; the resolutions are proposals, the operator decides. The canonical feature spec (`spec/project/feature/`, `spec/.spec-config.yml`) is not in the repository; the run used the vocabulary fixed in the agent prompt. Health of the run: 17 criteria checked (5 + 6 + 6), none deferred, no surface without a hit. No finding is `overlap` or `duplication`, so the formal `draft → ready` lock does not apply; the `revisit-after` items are preconditions in substance.

**Findings of 2026-11-17 — fate.**

1. `src/backend/app/common/body_limit.py:35` (prior-art, proceed) — still true. Moved: `main.py:427-431` → `:431-443`, `settings.py:1311` → `:1315`, `nginx.conf:84-85` → `:98-99`. Unchanged: `settings.py:441`, `values.yaml:122-123,926`, `exceptions.py:1016-1030`.
2. `docs/de/deployment/tenant-export-import.md:151` (prior-art, proceed) — still true (`:151-164`); the line "etwa 51 MiB" is at `:155`.
3. `spec/req/REQ-056_Mandanten-Lebenszyklus-Kontingente.md:370` (drift, proceed) — moved to `:371` (size rule) and `:373` (upload limit). Service `:486-490`, `:503`, `:514-518` and `_SPOOL_BYTES` `:162` still true. **Partly obsolete:** "new reason too_large" is wrong, the reason exists (`tenant_export.py:40`; `tenant_export_service.py:511-513`; AK-44 `REQ-056:710` "umgesetzt"). The note above ("gains `too_large`") is to be corrected when the feature is promoted.
4. `src/backend/app/domain/engines/tenant_export_engine.py:1000` (prior-art, proceed) — still true (`:1000-1003`, `_assemble` `:1263,1294`, service `:774`, `:1006-1013`). The worker check already exists (`run_import` `:1013`), so criterion 4 only removes the backend call.

The body note `values.yaml:2410-2428` (tmp 64Mi) moved to `:2468-2486`.

The block of 2026-11-17 as it stood in the frontmatter until this re-run:

```yaml
consistency_check:
  performed_at: 2026-11-17
  agent_version: feature-consistency-reviewer@1004fe514
  findings:
    - kind: prior-art
      target: src/backend/app/common/body_limit.py:35
      resolution: proceed
      evidence: "TENANT_IMPORT_MAX_UPLOAD_MB=512 (settings.py:441, main.py:427-431) is clamped at start to UPLOAD_SPOOL_BUDGET_MB=52 (settings.py:1311; values.yaml:122-123,926); 413 with the size exists (exceptions.py:1016-1030); edge already 513m (nginx.conf:84-85, _tenant_import_ingress.tpl)."
    - kind: prior-art
      target: docs/de/deployment/tenant-export-import.md:151
      resolution: proceed
      evidence: "Runbook section 'Archivgröße und /tmp' (DE+EN, :151-164) already names spool budget, backend /tmp, memory, worker /tmp; values.yaml:119-130 repeats it."
    - kind: drift
      target: spec/req/REQ-056_Mandanten-Lebenszyklus-Kontingente.md:370
      resolution: proceed
      evidence: "Export limit is effective storage quota + 10 % (service :486-490; default 2048 MiB) while import stops at ~500 MiB; worker /tmp overflow ends internal_error (service :503,514-518, _SPOOL_BYTES 32 MiB :162); operator decision: export stops at min(quota+10 %, import limit), new reason too_large."
    - kind: prior-art
      target: src/backend/app/domain/engines/tenant_export_engine.py:1000
      resolution: proceed
      evidence: "The archive is held in memory while verified (MAX_UNCOMPRESSED_BYTES 1 GiB; _assemble :1263,1294), in the backend request (service :774) and again in the worker (:1006); operator decision: verify only in the worker."
```

**New findings.**

- **Worker limit already at 2 GiB (prior-art, `helm/kamerplanter/values.yaml:1662`).** `celery-worker` and `backend` both have `limits.memory: 2Gi` (`:1662`, `:1022`); `backend-tmp` and `celery-worker-tmp` are `medium: Memory, sizeLimit: 64Mi` (`:2468-2482`). Open are only the tmp sizes and the spool budget, and a memory-backed `/tmp` counts against the same limit. Criteria 1 and 4 should name these real deltas.
- **Synchronous refusals (drift, `REQ-056:384`).** §8.4 step 6 checks at the request ("synchrone Ablehnung, nichts gespeichert"), AK-46 (`:687`) stores no upload and audits `refused:<Code>`, AK-34 (`:680`) answers 422 with nothing written; the service does this in `request_import` (`:773-786`). Verifying only in the worker turns synchronous 422/409 answers into asynchronous `failed` states, and criterion 5 amends only §8.3. See the open operator decision on criterion 4 below.
- **`too_large` exists (prior-art, proceed, `tenant_export.py:40`).** The delta is only `min(quota + 10 %, import limit)` and ENOSPC → `too_large`.
- **The worker does not know the chart's import limit (drift, `values.yaml:926`).** `UPLOAD_SPOOL_BUDGET_MB` (`:926`) and `TENANT_IMPORT_MAX_UPLOAD_MB` (`:929`) are set only under `controllers.backend`; the export runs in the worker (`tasks/tenant_export_tasks.py:31-40`), and `_size_limit` (`:486-490`) returns `None` for an unlimited quota. The worker sees only the settings default 512, neither the chart value nor the spool budget, so "every exported archive can be imported" does not hold safely. The test hook of criterion 3 should pin that the worker knows the same import limit.
- **Test hook 1 contradicts the operator decision (drift, this file `:57` against `:105`).** The hook says "(CI lane)", the decision says manual only (`workflow_dispatch`). A chart-contract block exists (`scripts/ci/assert_chart_contracts.sh:555-591`) and can carry the permanent check; without one the default values drift unnoticed.
- **Composition of the 500 MiB archive (prior-art, `tenant_export_engine.py:1003`).** `MAX_UNCOMPRESSED_BYTES` 1 GiB (`:1003`), `MAX_DOCUMENT_BYTES` 128 MiB (`:1007`), `MAX_ROWS` 1 000 000 (`:1012`); `_with_stored_bodies` holds objects twice (service `:1286-1311`); the browser hashes with `subtle.digest("SHA-256", await file.arrayBuffer())` (`src/frontend/src/utils/tenantImport.ts:47`). A 500 MiB archive passes only when photos dominate it; the worker's memory need and the hash in the browser are not named. Criterion 1 should define the composition.

**Criterion by criterion.**

- **Criterion 2** is met except for the new figure (`RequestBodyTooLargeError` names the limit).
- **Criterion 3** is testable as a unit test. Limit: an OOM kill caused by the memory-backed `/tmp` still ends as `internal_error` after 6 h (stale sweep, service `:1402-1405`); that belongs in the risks.
- **Criterion 4** is the critical point (proposal: adjust). Four things hang on the synchronous archive check today: the member mapping (`old_key in known`, service `:962-968`), the quota check, the catalogue check and the audit entry `refused:<Code>`. On a failure the record holds only the code and the missing catalogue entries (`_fail_import` `:1100-1111`), not the affected rows; between F-15 and F-17 the UI would lose the row-exact message `IMPORT_MEMBER_NOT_FOUND`. Its half sentence "the backend's memory limit does not grow": `backend-tmp` has to grow above 513 Mi and counts against the 2 Gi — accept that or put `/tmp` on disk, and name which.
- **Criterion 5** should additionally name REQ-056 §13.6 (`:580`), AK-44 (`:710`), AK-49 (`:685`), the comment `values.yaml:109-130` and the EN mirror.

**Already implemented:** 413 naming the limit, `too_large`, edge 513m, the worker check, the worker limit of 2 Gi.

**Cross-feature (R-19).**

- The order F-15 → F-16 → F-17 is right. Two dependencies were not recorded: F-16 depends on F-15 (sizes), and F-17 criterion 5 depends on F-16 (phase "Messwerte"); the roadmap names only "F-17 after F-15".
- Coupling of criterion 4 and F-17: either F-15 carries the interim solution for asynchronous refusals (option B below), or both features ship in the same sprint without a release in between.
- Sprint-value verifier: F-17 criterion 1 does not prove the chain (preview and import without a second upload, neither completeness nor size). Closest to the roadmap promise "complete" is F-16 criterion 5. Chain-proving would be an integration test "pre-check → import of the stored archive with readings → empty difference" as an extended hook on F-17 criterion 1. Size (criterion 1 here) stays a manual proof after the operator decision.
- One installation: restoring beside the existing original fails on own species with the same scientific name (runbook `:136-137`). The manual 500 MiB test and every demo need a tenant without own species or an original deleted beforehand.
- Stale texts on "one installation": REQ-056 §8.1 (`:337`, "Installation wechseln"), runbook `:3`, roadmap origin "O-4 Umzug" — spec maintenance, not a blocker.
- No overlap with other features: F-20 did the export part, F-12 is done.

**Issue #3140 (read 2026-11-27; the reviewer could not).** The issue lists exactly F-15, F-16, F-17 in this serial order (all change `tenant_export_service.py`), which matches the feature set and the two dependencies recorded now. Its decisions of 2026-11-27 (worker memory limit rises, the 500 MiB test is manual only, privacy findings on the archive go into their own lane) agree with the sections of the three files; it names two privacy points beyond the list in this file (reason for a platform export, DSFA note), also outside R-19. It does not state the "one installation" decision. It decides none of the open points: it takes "the check runs in the worker only" for F-15 as given without saying what stays synchronous (so it fits option B and speaks against option A, which would move that sentence to F-17); it describes F-17 as "step-up on the archive hash, 24-hour expiry, import list with phases" without a validity period, a binding to the same admin (D2) or a rule for where archive errors appear (D1); and it does not mention the per-document validation of REQ-056 §12.4 or any spec/runbook amendment. One item is stale: it lists the abort reason `too_large` as open work, the reason exists. No point of the issue is left without a feature.

**Edits required before `ready`** (the report's verdict for F-15: ready after edits; translated):

1. Make criterion 4 precise along option B.
2. Extend criterion 5 by §8.4, AK-34, AK-44, AK-46, AK-49, §13.6 and the runbook table.
3. Switch hook 1 to `workflow_dispatch` and add a chart-contract check.
4. Extend hook 3 by "the worker knows the import limit".
5. Name the composition of the 500 MiB archive.
6. Correct the consistency note on `too_large` and on the worker limit of 2 Gi.

### Re-run 2026-11-28

Manueller, rein lesender Durchgang gegen develop `17e1034d2`, zusammen für F-15, F-32, F-17 und F-16. Auslöser: die Betreiberentscheidungen vom 2026-11-27 (Option B, `/tmp` auf Disk, D1, D2, Dokumentprüfung als eigenes Feature), die danach umgeschriebenen Kriterien und das neue Feature F-32 mit überschneidendem Umfang. Es lief kein Test; jede Aussage über heutiges Verhalten stammt aus dem Lesen der genannten Stelle. Abweichung vom Regelweg: Der Lauf ist ein manueller Durchgang, obwohl der Agent `feature-consistency-reviewer` verfügbar ist. Der Auftrag kam an einen Subagenten, der selbst keinen Agenten starten darf; nach `spec/project/feature/` §Consistency check ist das ein Workflow-Health-Befund, und der Lauf über den Agenten ist nachzuholen, sobald sich an den Kriterien etwas ändert.

Seit dem Lauf vom 2026-11-27 (develop `cc8531492`) hat sich von den zitierten Dateien nur `src/backend/app/common/dependencies.py` (+2 Zeilen) und `src/backend/app/domain/models/site.py` (+13 Zeilen) geändert (`git diff --stat cc8531492 17e1034d2`); alle anderen Zeilenanker dieses Features wurden nachgelesen und stimmen.

**Befunde vom 2026-11-27 — Verbleib.**

1. `helm/kamerplanter/values.yaml:1662` (prior-art) — erledigt. Established: `limits.memory: 2Gi` für Backend (`:1022`) und Worker (`:1662`); beide `/tmp`-Volumes `medium: Memory`, `sizeLimit: 64Mi` (`:2468-2486`; der Lauf vom 27.11. nannte `:2468-2482`). acceptance-1, -2 und -7 nennen die Deltas.
2. `spec/req/REQ-056_Mandanten-Lebenszyklus-Kontingente.md:384` (drift) — entschieden: Option B (2026-11-27). acceptance-5 legt fest, was synchron bleibt, acceptance-6 die asynchrone Ablehnung, acceptance-8 zieht §8.4 Schritt 6, AK-34 und AK-46 nach.
3. `src/backend/app/domain/models/tenant_export.py:40` (prior-art, proceed) — unverändert richtig.
4. `helm/kamerplanter/values.yaml:926` (drift) — erledigt durch acceptance-3 und seinen Hook. Korrigierter Anker: `TENANT_IMPORT_MAX_UPLOAD_MB` steht in `:929`, das Spool-Budget in `:926`.
5. `project/features/tenant-archive-size-limits.md:57` (drift) — erledigt: Hook 1 ist `workflow_dispatch`, die Dauerprüfung liegt als Chart-Contract an acceptance-7.
6. `src/backend/app/domain/engines/tenant_export_engine.py:1003` (prior-art) — erledigt: acceptance-1 nennt die Zusammensetzung; der Hash im Browser steht im Hook und in den Risiken.

Der Block vom 2026-11-27, wie er bis zu diesem Lauf im Frontmatter stand:

```yaml
consistency_check:
  performed_at: 2026-11-27
  agent_version: feature-consistency-reviewer@unknown
  findings:
    - kind: prior-art
      target: helm/kamerplanter/values.yaml:1662
      resolution: revisit-after Kriterium 1/4 nennen die echten Deltas (tmp-Größen, Spool-Budget)
      evidence: "celery-worker limits.memory: 2Gi (:1662), backend 2Gi (:1022); backend-tmp und celery-worker-tmp 'medium: Memory, sizeLimit: 64Mi' (:2468-2482)"
    - kind: drift
      target: spec/req/REQ-056_Mandanten-Lebenszyklus-Kontingente.md:384
      resolution: revisit-after Kriterium 4 legt fest, was synchron bleibt, und Kriterium 5 nennt §8.4, AK-34, AK-46
      evidence: "§8.4 Schritt 6: 'Geprüft wird am Antrag (synchrone Ablehnung, nichts gespeichert)'; AK-46 :687 'speichert keinen Upload und auditiert refused:<Code>'; AK-34 :680 '422 … nichts geschrieben'; service request_import :773-786"
    - kind: prior-art
      target: src/backend/app/domain/models/tenant_export.py:40
      resolution: proceed
      evidence: "TenantExportFailureReason = Literal['too_large', ...]; tenant_export_service.py:511-513 'except ArchiveTooLargeError … _fail_export(claimed, \"too_large\")'; AK-44 REQ-056:710 'umgesetzt'"
    - kind: drift
      target: helm/kamerplanter/values.yaml:926
      resolution: revisit-after Test-Hook zu Kriterium 3 pinnt, dass der Worker dieselbe Importgrenze kennt
      evidence: "UPLOAD_SPOOL_BUDGET_MB (:926) und TENANT_IMPORT_MAX_UPLOAD_MB (:929) stehen nur unter controllers.backend; der Export läuft im Worker (tasks/tenant_export_tasks.py:31-40); _size_limit :486-490 gibt None bei unbegrenztem Kontingent"
    - kind: drift
      target: project/features/tenant-archive-size-limits.md:57
      resolution: revisit-after Test-Hook 1 auf workflow_dispatch umgeschrieben und Chart-Contract als Dauerprüfung ergänzt
      evidence: "Hook: '(CI lane) — pending' gegen :105 'läuft nur manuell (workflow_dispatch)'; Chart-Contract-Block existiert: scripts/ci/assert_chart_contracts.sh:555-591"
    - kind: prior-art
      target: src/backend/app/domain/engines/tenant_export_engine.py:1003
      resolution: revisit-after Kriterium 1 definiert die Zusammensetzung des 500-MiB-Archivs
      evidence: "MAX_UNCOMPRESSED_BYTES 1 GiB (:1003), MAX_DOCUMENT_BYTES 128 MiB (:1007), MAX_ROWS 1 000 000 (:1012); _with_stored_bodies hält Objekte doppelt (service :1286-1311); Browser-Hash 'subtle.digest(\"SHA-256\", await file.arrayBuffer())' (src/frontend/src/utils/tenantImport.ts:47)"
```

**Neue Befunde.**

- **Synchron bleibt, was das Archiv nicht braucht (drift, proceed).** Established: `request_import` prüft heute Rolle (`tenant_export_service.py:756-757`), Größe (`:758-759`) und Step-up (`:761-771`), bevor es das Archiv öffnet, danach `_verified_archive` (`:774`), die Zuordnung (`:775`), den Plan (`:776-778`), die Kontingente (`:779`) und den Objektspeicher (`:780-781`). Von der Zuordnung braucht nur die Frage „ist der Schlüssel ein Mitglied des Archivs“ das Archiv (`known`, `:962`, `:968`); Konto, Rolle und Scopes kommen aus dem Antrag (`:965-984`). Nach Option B bleiben Rolle, Größe, Step-up, „Plan vorhanden“ und E-Mail → Konto synchron; der Abgleich der Mitgliedsschlüssel, die Kontingente (§8.4 Schritt 6) und die Katalogprüfung laufen nur noch im Worker, der sie heute schon ausführt (`:1013`, erneute Kontingentprüfung vor der Gründung laut Moduldoku `:42-44`).
- **Ablehnungsdetails am Datensatz (prior-art, proceed).** Established: `_fail_import` speichert den Code immer, die Einträge aber nur für `IMPORT_MISSING_CATALOG_ENTRIES`, gekappt auf 200 (`:1105`); die Statuskarte zeigt Code und fehlende Katalogeinträge (`TenantImportStatusCard.tsx:241-266`). acceptance-6 verallgemeinert das auf jeden Code. REQ-056 §13.5 nennt den Bericht „Anzahl je Collection; keine Inhalte“ (`:565`); die Details sind Bezeichner (Collection, Schlüssel, Feld, Pfad), keine Feldwerte, und §13.5 wird mit acceptance-8 ergänzt.
- **Überschneidung mit F-17 (overlap, proceed).** Begründung für `proceed`: F-15 liefert die Speicherung der Details und ihre Anzeige an der Statuskarte eines einzelnen Imports, F-17 zeigt denselben Datensatz zusätzlich in der Importliste. Es gibt eine Quelle (den Import-Datensatz) und zwei Ansichten; kein Kriterium wird doppelt umgesetzt. Mit Option B ist die zeilengenaue Meldung `IMPORT_MEMBER_NOT_FOUND` für unbekannte E-Mail-Adressen auch zwischen F-15 und F-17 vorhanden, ein Zwischenstand ohne sie entsteht nicht; die Kopplung „F-15 und F-17 ohne Zwischenrelease“ aus dem Lauf vom 27.11. entfällt.
- **Überschneidung mit F-32 (overlap, proceed).** Begründung für `proceed`: F-32 fügt der Hintergrundprüfung einen weiteren Ablehnungsgrund hinzu und nutzt für seine Einträge das Detailfeld aus acceptance-6. F-15 definiert das Feld, F-32 füllt es; deshalb steht F-32 in der Reihenfolge nach F-15.
- **Worker-`/tmp` (prior-art, proceed mit offenem Umsetzungspunkt).** Established: Der Worker schreibt und liest das Archiv über `SpooledTemporaryFile(max_size=_SPOOL_BYTES)` (`:503`, `:1006`; 32 MiB, `:162`), hält es beim Prüfen im Speicher (`tenant_export_engine.py:1000-1003`) und ersetzt die Objekte durch eine zweite Kopie (`_with_stored_bodies`, `tenant_export_service.py:1286-1312`); `celery-worker-tmp` ist speicherbasiert mit 64 Mi. Entschieden ist nur `backend-tmp`. Unestablished: ob ein 500-MiB-Archiv mit speicherbasiertem Worker-`/tmp` unter 2 GiB bleibt; das klärt erst der manuelle Lauf zu acceptance-1 (nicht durchgeführt). Siehe „Offene Punkte“.

**Umgesetzte Edits aus dem Lauf vom 2026-11-27** (alle sechs): Kriterium 4 entlang Option B (jetzt acceptance-5 und -6), Kriterium 5 erweitert (acceptance-8), Hook 1 auf `workflow_dispatch` mit Chart-Contract, Hook 3 um „der Worker kennt die Importgrenze“, Zusammensetzung des 500-MiB-Archivs (acceptance-1), Notizen zu `too_large` und zum Worker-Limit korrigiert (oben datiert vermerkt). Zusätzlich: altes Kriterium 3 in acceptance-3 und -4 geteilt, `/tmp` des Backends als acceptance-7.

**Verhältnis der vier Features (R-19).** F-15 hängt von keinem der anderen ab. F-32, F-17 und F-16 setzen F-15 voraus (Hintergrundprüfung, Detailfeld, Größen). Die Reihenfolge F-15 → F-32 → F-17 → F-16 trägt; Einzelheiten in `project/sprints/0005-garten-aus-archiv-vollstaendig-wiederherstellen.md`.

**Ergebnis:** kein ungelöster Befund; F-15 ist `ready`.

### Agentenlauf 2026-11-28

Lauf des `feature-consistency-reviewer` (`agent_version: feature-consistency-reviewer@unknown`) am 2026-11-28 gegen den Stand `3a8c33e43`, von der Hauptsitzung gestartet; die Befunde stehen sinngemäß im Frontmatter. Damit ist der im manuellen Durchgang vermerkte Workflow-Health-Befund erledigt. Die Einarbeitung unten stammt vom selben Subagenten wie der manuelle Durchgang; die zitierten Stellen wurden nachgelesen, ein Test lief nicht. Nach dieser Einarbeitung lässt die Hauptsitzung den Agenten erneut laufen.

Der Block des manuellen Durchgangs vom 2026-11-28, wie er bis zu diesem Lauf im Frontmatter stand:

```yaml
consistency_check:
  performed_at: 2026-11-28
  agent_version: manual-2026-11-28
  findings:
    - kind: prior-art
      target: helm/kamerplanter/values.yaml:2468
      resolution: proceed
      evidence: "backend-tmp und celery-worker-tmp: 'type: emptyDir, medium: Memory, sizeLimit: 64Mi' (:2468-2486); limits.memory 2Gi für backend (:1022) und celery-worker (:1662); UPLOAD_SPOOL_BUDGET_MB 'max 52 …' (:926). Die Deltas stehen in acceptance-1, -2 und -7; backend-tmp auf Disk ist am 2026-11-27 entschieden."
    - kind: drift
      target: spec/req/REQ-056_Mandanten-Lebenszyklus-Kontingente.md:384
      resolution: proceed
      evidence: "§8.4 Schritt 6 'Geprüft wird am Antrag (synchrone Ablehnung, nichts gespeichert)', AK-34 (:680) '422 … nichts geschrieben', AK-46 (:687) 'speichert keinen Upload und auditiert refused:<Code>' gegen acceptance-5/-6; Option B am 2026-11-27 entschieden, acceptance-8 zieht die Stellen nach."
    - kind: prior-art
      target: src/backend/app/domain/models/tenant_export.py:40
      resolution: proceed
      evidence: "TenantExportFailureReason enthält 'too_large'; tenant_export_service.py:511-513 beendet den Export damit; AK-44 (REQ-056:710) 'umgesetzt'. Delta nur: min(Kontingent + 10 %, Importgrenze), unbegrenztes Kontingent (_size_limit :486-490 gibt None) und ENOSPC (heute internal_error, :514-518)."
    - kind: drift
      target: helm/kamerplanter/values.yaml:929
      resolution: proceed
      evidence: "TENANT_IMPORT_MAX_UPLOAD_MB steht nur unter controllers.backend (:929; einziger Treffer im Chart), der Export läuft im Worker (tasks/tenant_export_tasks.py:31-32); acceptance-3 und sein Hook verlangen dieselbe Grenze im Worker."
    - kind: prior-art
      target: src/backend/app/domain/engines/tenant_export_engine.py:1003
      resolution: proceed
      evidence: "MAX_UNCOMPRESSED_BYTES 1 GiB (:1003), MAX_DOCUMENT_BYTES 128 MiB (:1007), MAX_ROWS 1 000 000 (:1012); acceptance-1 nennt die Zusammensetzung des 500-MiB-Archivs."
    - kind: prior-art
      target: src/backend/app/domain/services/tenant_export_service.py:1013
      resolution: proceed
      evidence: "run_import ruft '_verified_archive(buffer)' (:1013) und speichert den Code über _fail_import (:1072-1112); acceptance-5 entfernt nur den Aufruf im Antrag (:774), acceptance-6 ergänzt die Details am Datensatz (heute nur fehlende Katalogeinträge, :1105)."
    - kind: prior-art
      target: scripts/ci/assert_chart_contracts.sh:555
      resolution: proceed
      evidence: "Block '#2138 — the tenant import's own body limit' (ab :555) rendert das Chart und prüft die Importgrenze; der Hook zu acceptance-7 erweitert ihn um /tmp und Spool-Budget."
    - kind: overlap
      target: F-17
      resolution: proceed
      evidence: "acceptance-6 (Ablehnungsdetails an Datensatz und Statuskarte) und F-17 acceptance-6 (fehlgeschlagene Vorprüfung in der Importliste) zeigen dieselben Details; Begründung in den Consistency notes (Re-run 2026-11-28)."
    - kind: overlap
      target: F-32
      resolution: proceed
      evidence: "F-32 schreibt seine abgelehnten Dokumente in dasselbe Detailfeld, das acceptance-6 einführt; Begründung in den Consistency notes (Re-run 2026-11-28)."
```

**Befunde und Einarbeitung.**

- **Audit der synchronen Ablehnungen (drift, proceed).** Established: `_audit_import_refused` wird nur im `except`-Block aufgerufen (`tenant_export_service.py:782-786`); Rolle (`:755-757`), Größe (`:758-759`) und Step-up (`:761-771`) lösen davor aus und schreiben keinen Audit-Eintrag des Imports. In `step_up_service.py` gibt es keinen Audit-Aufruf (Suche nach `audit` ohne Treffer). acceptance-5 und sein Hook behaupten diese drei Einträge nicht mehr. Die Entscheidung D1 nennt Rolle, Größe und Step-up „nur im Audit“; tatsächlich stehen sie heute in keinem Import-Audit (siehe „Offene Punkte“).
- **Überschneidung mit F-17 (overlap, proceed).** Begründung für `proceed`: Nach F-15 prüft die Upload-Antwort „Plan vorhanden“ und „E-Mail → Konto“ synchron; F-17 verschiebt Zuordnung und Plan an die Start-Route und nimmt diese beiden Prüfungen mit. F-15 liefert damit einen Zwischenstand, den F-17 planmäßig ersetzt, kein zweites Mal baut. Der Test zu `request_import` aus F-15 wird in F-17 angepasst; das steht dort im Hook zu acceptance-7.
- **„Jedes exportierte Archiv ist importierbar“ (drift, proceed).** Established: Der Schreiber prüft nur die Bytegrenze (`tenant_export_engine.py:899-901`); der Leser hat acht weitere Grenzen (Anker im Frontmatter). Die Zusage der Beschreibung gilt erst mit acceptance-9.
- **Synchrone Gründe nicht abschließend (drift, proceed).** Established: `_require_person` (`:755`), fehlender Objektspeicher (`:780-781`), Ratenlimit (`router.py:213`). acceptance-5 sagt „darunter“.
- **Einträge tragen Werte aus dem Archiv (drift, proceed).** Established: `attachments/<_key>: <mime>` (`:901`), `objects/<path>: …` (`:905-907`). acceptance-6 nennt Bezeichner und schließt nur Datensatz- und Dateiinhalte aus; F-32 acceptance-2 schließt für seine Einträge den abgelehnten Wert aus.
- **`/tmp` des Workers auf Disk (drift, proceed).** Betreiberentscheidung 2026-11-28. Unestablished: Ein `emptyDir` auf Disk über seinem `sizeLimit` führt nach Kubernetes-Verhalten zur Räumung des Pods, nicht zu „kein Platz“ im Prozess; das ist hergeleitet, nicht im Repository belegt, und würde ein Lauf mit zu kleinem `sizeLimit` zeigen (nicht durchgeführt). acceptance-4 verspricht deshalb nicht mehr, dass ein volles `/tmp` immer als „zu groß“ endet, sondern dass die Größengrenze vorher greift; der ENOSPC-Fall bleibt für echte volle Platten und Docker Compose.

**Ergebnis:** alle sechs Befunde eingearbeitet; F-15 ist `ready`, vorbehaltlich des erneuten Agentenlaufs.

### Stand nach dem zweiten Agentenlauf (2026-11-28)

Zweiter Lauf des `feature-consistency-reviewer` (`feature-consistency-reviewer@unknown`) am 2026-11-28 gegen `22ec65763`, von der Hauptsitzung gestartet; dazu ein Versuch der Hauptsitzung gegen TimescaleDB und drei Betreiberentscheidungen. Die Befunde beider Agentenläufe stehen im Frontmatter (angehängt, nicht ersetzt). Die Einarbeitung stammt vom Subagenten der Planungssitzung; die zitierten Stellen wurden nachgelesen, ein eigener Test lief nicht.

- **Lesegrenzen offen formuliert (drift, proceed).** Established: Der Leser lehnt zusätzlich zu den schon genannten Grenzen ab bei `manifest.json` über 1 MiB (`tenant_export_engine.py:1170`, `MAX_TENANT_JSON_BYTES` `:995`), `tenant.json` über 1 MiB (`:1172`), Schachtelungstiefe über 32 (`:998`, `:1065`) und einem Eintrag über der Objektgrenze (`:1189`); die Objektprüfung lehnt nie importierte Dateitypen ab (`tenant_export_service.py:184`, `:900`). acceptance-9 zählt nicht mehr auf, sondern bindet an „was Archivleser und Objektprüfung annehmen“.
- **Manifestgrenze (drift, proceed).** Established: Das Manifest führt je Datei einen Eintrag und darf 1 MiB nicht überschreiten (`:1170`). Unestablished: wie viele Bytes ein Eintrag belegt; die Hauptsitzung schätzt rund 150 Byte, das wären etwa 7 000 Dateien. Ein Archiv von 500 MiB aus Fotos von rund 1 MiB hat einige Hundert Einträge und bleibt weit darunter; ein Garten mit vielen Tausend kleinen Dateien reißt die Grenze. Festlegung der Planung: Die Grenze bleibt in F-15 unverändert, weil nicht belegt ist, dass ein größeres Manifest sicher ist (der Leser hält es ganz im Speicher); der Export lehnt ab, was der Import ablehnen würde (acceptance-9), und acceptance-1 nennt die realistische Objektzahl. Ob die Grenze steigen soll, steht unter „Offene Punkte“.
- **Audit früher Ablehnungen (drift, proceed; Betreiberentscheidung C).** Established: Rolle (`tenant_export_service.py:756-757`; im Router schon durch `require_platform_admin`, `api/v1/tenant_exports/router.py:228`), Größe (`:758-759`) und Step-up (`:761-771`) schreiben heute keinen Eintrag; der Hash des Uploads liegt ab `:760` vor. Umsetzbar ist ein Eintrag überall dort, wo ein angemeldetes Konto bekannt ist. Nicht umsetzbar: eine Anfrage, die die Body-Grenze vor der Route abweist (`main.py:431-443`, nginx `client_max_body_size`, `nginx.conf:98-99`), und eine unangemeldete Anfrage; beide kennen kein Konto. acceptance-10 nennt diese Grenze. Damit stimmt D1 („nur im Audit“) für Rolle, Bestätigung und die Größenprüfung des Dienstes.

Verweise in älteren Abschnitten auf „F-17 acceptance-6“ oder „acceptance-8“ (Importliste) meinen seit der Teilung von F-17 das Kriterium F-33 acceptance-2.

**Ergebnis:** beide Befunde eingearbeitet; F-15 ist `ready`, vorbehaltlich des dritten Agentenlaufs. Zehn Kriterien; eine Teilung hat der Betreiber für F-15 nicht entschieden.

### Stand nach dem dritten Agentenlauf (2026-11-28)

Dritter Lauf des `feature-consistency-reviewer` (`feature-consistency-reviewer@unknown`) am 2026-11-28 gegen `b3c7f6eba`, von der Hauptsitzung gestartet; dazu weitere Messungen der Hauptsitzung gegen TimescaleDB und zwei Betreiberentscheidungen (D, E). Die Einarbeitung stammt vom Subagenten der Planungssitzung; die zitierten Stellen wurden nachgelesen, ein eigener Test lief nicht.

- **Abbruchgrund für die Lesegrenzen (drift, proceed).** Established: `TenantExportFailureReason` kennt `too_large`, `tenant_not_exportable`, `storage_unavailable` und `internal_error` (`domain/models/tenant_export.py:40`). Für ein Archiv, das der Import nicht läse, kommt der Grund `not_importable` hinzu; `too_large` bleibt der Grund der Bytegrenze (acceptance-3, -4). Die verletzte Grenze steht am Export-Datensatz und in der Statusanzeige (acceptance-9); REQ-056 §13.3 wird mit acceptance-8 ergänzt.
- **Objektzahl als wirksame Grenze.** Das Runbook nennt neben der Größe die Zahl der Dateien: `manifest.json` darf 1 MiB nicht überschreiten, das entspricht geschätzt einigen Tausend Dateien (nicht gemessen). Der Handlauf zählt jede Datei, die ein Foto zum Archiv beiträgt, und hält die Größe des Manifests fest; damit liegt nach dem Handlauf eine Messung vor.
- **Manifestgrenze anheben** bleibt eine offene, nicht blockierende Betreiberfrage (unten).

**Ergebnis:** eingearbeitet; F-15 ist `ready`, vorbehaltlich des nächsten Agentenlaufs.

### Umsetzung 2026-11-28 (Branch `feat/3140-f15-archive-size-limits`)

Umgesetzt von einem `fullstack-developer`-Subagenten. Was von den Kriterien abweicht oder sie präzisiert:

- **Exportgrenze und Importgrenze.** Die Importgrenze, an der der Export abbricht, ist `min(TENANT_IMPORT_MAX_UPLOAD_MB, UPLOAD_SPOOL_BUDGET_MB − 1)` MiB (`app/common/dependencies.py`, `tenant_import_max_upload_bytes`) — dieselbe Zahl, die die Route über die Body-Grenze tatsächlich annimmt. Unter Docker Compose (Budget-Default 52) heißt das rund 51 MiB für Export und Import.
- **Lesegrenzen zur Laufzeit.** `read_tenant_archive` liest seine Grenzen jetzt beim Lesen aus den Modulkonstanten (Parameter `None`), und Import wie Export rufen ihn über eine gemeinsame Methode (`TenantExportService._read_archive`) — damit lehnt der Export genau ab, was der Import ablehnt, ohne die Grenzen nachzubauen. Die Meldungen des Lesers nennen die Grenze jetzt als Zahl (`failure_detail`).
- **Worker-`/tmp` 1536Mi statt „größer als die Exportgrenze“.** Mit `--concurrency=2` können zwei Bulk-Läufe gleichzeitig je ein Archiv an der Grenze schreiben; der Chart-Contract prüft `concurrency × (Grenze + maxFileSizeMb + 1)`.
- **Rollen-Audit an der Route.** Die Ablehnung durch `require_platform_admin` geschieht vor dem Dienst; eine vorgeschaltete Abhängigkeit (`audit_refused_import_caller`) schreibt den Eintrag und verlässt sich auf die Auflösungsreihenfolge von FastAPI (vom API-Test gepinnt).
- **`verified` ist bis zur Prüfung `null`** (Modell, API und Statuskarte), `source_format` steht am Antrag als das Format, das der Leser liest.
- **Kontingente nur noch im Lauf** (Option B). Die Zählung der Mitglieder braucht den Eigentümer aus dem Archiv und bleibt deshalb ganz im Worker.
- **Offen:** der Handlauf (acceptance-1) und der `workflow_dispatch`-Workflow dafür; acceptance-8 wartet auf das Review der Spec-Diffs.

### Re-run 2026-12-10 (Übertrag nach Sprint 6)

**Abweichungsvermerk (Betreiberentscheidung 2026-12-10), vor dem Schreiben von `sprint: 6` eingetragen.** Der Betreiber schließt Sprint 5, obwohl F-15 nicht fertig ist: Er hat den Handlauf zu acceptance-1 verschoben. F-15 bleibt `in_progress` und zieht als offener Übertrag in Sprint 6; es wird weder als fertig noch als übersprungen geführt, und der Hook zu acceptance-1 schließt weiter nur mit `passing` (Entscheidung vom 2026-11-28). Der Satz „ohne bestandenen Handlauf schließt Sprint 5 nicht“ unter „Betreiberentscheidungen 2026-11-28“ ist damit für den Sprintabschluss ersetzt; für F-15 selbst gilt er weiter. Offen bleiben acceptance-1 (Handlauf mit rund 500 MiB) und acceptance-8 (Review von Runbook und Spec).

Lauf von `feature-consistency-reviewer@8ed73f4c1` gegen `8ed73f4c1`, nur lesend, kein Test gelaufen; Auslöser ist allein der Wechsel des Felds `sprint` von 5 auf 6. Die 30 Befunde vom 2026-11-28 hat der Agent auftragsgemäß nicht neu hergeleitet. **Verdikt: Der Übertrag ist gegenüber R-27 konfliktfrei.**

**Überschneidung mit F-28 (proceed).** Belegt: F-28 führt als offenen Punkt, dass der Mandanten-Export die HA-Entitäts-IDs des `sensor_mapping` mitträgt (`tenant_export_engine.py:437-439`). Begründung: Kein Kriterium von F-15 betrifft, was der Export weglässt; der offene Rest von F-15 (Handlauf, Review) ändert keinen Code. Die Frage gehört zu F-28 und R-19, nicht in dieses Feature.

**Stand des offenen Rests (belegt).** acceptance-2 bis -7, -9 und -10 sind abgehakt, ihre Hooks `passing`; -1 und -8 sind offen mit `pending`. Vorhanden sind REQ-056 §8.3, §8.4, §13.3, §13.5, §13.6 und AK-34/44/46/49/51–54 (`:367-814`), die Runbook-Abschnitte „Wenn der Import ablehnt“, „Archivgröße und /tmp“ und „Handlauf mit rund 500 MiB“ (DE `:223`, `:322`, `:359`; EN an denselben Zeilen), der `tenantExport`-Kommentar in `helm/kamerplanter/values.yaml:113-172` und `src/backend/scripts/measure_tenant_archive.py`. Einen `workflow_dispatch`-Workflow für den Handlauf gibt es unter `.github/workflows` nicht; die Aussage des Hooks stimmt. Nicht belegt: der Inhalt der Abschnitte gegen acceptance-8 und der `mkdocs`-Lauf.

**Folge des Übertrags.** Sprint 6 ist `planned`. F-15 kann erst auf `done` gehen, wenn Sprint 6 `active` oder `review` ist; ein bestandener Handlauf vor dem Sprintstart schließt F-15 nicht.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-11-28
  agent_version: feature-consistency-reviewer@unknown
  findings:
    - kind: drift
      target: src/backend/app/domain/services/tenant_export_service.py:773
      resolution: proceed
      evidence: "refused:<Code> wird nur im Block :773-786 auditiert; Rolle (:755-757), Größe (:758-759) und Step-up (:761-771) lösen davor ohne Audit-Eintrag des Imports aus. acceptance-5 und sein Hook nennen nur noch, was existiert."
    - kind: overlap
      target: F-17
      resolution: proceed
      evidence: "'Unbekannter Plan' und 'Zuordnung zeilengenau' liegen hier an der Upload-Antwort und wandern mit F-17 an die Start-Route; F-17 schreibt den Test zu request_import um. Begründung in den Consistency notes (Agentenlauf 2026-11-28)."
    - kind: drift
      target: src/backend/app/domain/engines/tenant_export_engine.py:899
      resolution: proceed
      evidence: "_check_size prüft nur die Bytegrenze (:899-901); der Leser lehnt zusätzlich ab: 200 000 Einträge (:992), 1 GiB entpackt (:1003), 128 MiB Dokumente (:1007), 250 000 Zeilen je Teil (:1011), 1 000 000 gesamt (:1012), Kompressionsrate 100 (:1017), Zeile 1 MiB (:1022), 5 000 000 JSON-Werte (:1026). Neues Kriterium acceptance-9."
    - kind: drift
      target: src/backend/app/domain/services/tenant_export_service.py:755
      resolution: proceed
      evidence: "Synchron lehnen auch _require_person (:755), 'no object storage' (:780-781), das Ratenlimit (api/v1/tenant_exports/router.py:213) und die Step-up-Sperre ab; acceptance-5 zählt nicht mehr abschließend auf."
    - kind: drift
      target: src/backend/app/domain/services/tenant_export_service.py:901
      resolution: proceed
      evidence: "Die Einträge tragen Werte aus dem Archiv: Anhangsschlüssel mit angegebenem Dateityp (:901), Objektpfade (:905-907). 'keine Inhalte' in acceptance-6 präzisiert."
    - kind: drift
      target: helm/kamerplanter/values.yaml:2478
      resolution: proceed
      evidence: "Betreiberentscheidung 2026-11-28: celery-worker-tmp (heute medium: Memory, 64Mi, :2478-2486) kommt auch auf Disk; acceptance-4 und -7 umformuliert."
    - kind: drift
      target: src/backend/app/domain/engines/tenant_export_engine.py:1170
      resolution: proceed
      evidence: "Zweiter Lauf: acceptance-9 zählte die Lesegrenzen abschließend auf und ließ aus: manifest.json ≤ 1 MiB (:1170, MAX_TENANT_JSON_BYTES :995), tenant.json 1 MiB (:1172), Schachtelungstiefe 32 (:998, :1065), Eintrag über der Objektgrenze (:1189), nie importierte Dateitypen (tenant_export_service.py:184, :900). Aufzählung geöffnet; Manifestgrenze in acceptance-1, -9 und den Risiken."
    - kind: drift
      target: src/backend/app/domain/services/tenant_export_service.py:755
      resolution: proceed
      evidence: "Zweiter Lauf und Betreiberentscheidung C (2026-11-28): Rolle, Größe und Bestätigung schreiben heute keinen Audit-Eintrag (:755-771); neues Kriterium acceptance-10 mit benannter Grenze (413 vor der Route, unangemeldete Anfrage)."
    - kind: drift
      target: src/backend/app/domain/models/tenant_export.py:40
      resolution: proceed
      evidence: "Dritter Lauf: acceptance-9 verlangte 'einen Grund, der die Grenze benennt', TenantExportFailureReason (:40) kennt aber nur too_large, tenant_not_exportable, storage_unavailable, internal_error. Neuer Grund not_importable benannt; Runbook nennt die Objektzahl als wirksame Grenze, der Handlauf zählt alle Dateien je Foto."
    - kind: drift
      target: helm/kamerplanter/values.yaml:1705
      resolution: proceed
      evidence: "Betreiberentscheidung 2026-12-05: Speicherlimit des Workers 3Gi statt 2Gi (REQ-056 v1.10 AK-54). Gemessen im Review von PR #3196: Export-Rücklesen +4 MiB, Import +203 MiB je 200 MiB Fotos, Datensätze rund 5,4-fach (+316 MiB für 59 MiB JSONL); zwei Importe an der Grenze 2 x (512 + 700) + 512 = 2936 MiB. acceptance-7 und das Risiko umformuliert; der Chart-Contract prüft die Summe, auch für den Bulk-Worker."
    - kind: drift
      target: src/backend/app/common/auth.py
      resolution: proceed
      evidence: "Betreiberentscheidung 2026-12-05: Der Vorfilter der Import-Upload-Grenze (bearer_token_claims_platform_admin) bleibt wie gebaut — ein von dieser Installation signiertes Admin-Zugriffstoken öffnet die große Grenze auch abgelaufen, höchstens so alt wie ein Refresh-Token, damit ein abgelaufenes Token 401 statt 413 bekommt."
```

### Re-run 2026-12-10, zweiter Lauf (eigener Sprint 7)

**Abweichungsvermerk (Betreiberentscheidung 2026-12-10, zweite Runde).** F-15 fährt nicht in Sprint 6 mit. Sprint 5 bleibt geschlossen; F-15 liegt in einem eigenen Sprint 7, der nur F-15 enthält (`project/sprints/0007-garten-von-500-mib-exportieren-und-importieren.md`, `planned`), damit Sprint 6 nicht vom verschobenen Handlauf abhängt. F-15 bleibt `in_progress`; der Hook zu acceptance-1 schließt weiter nur mit `passing`. **Der Abschnitt „Re-run 2026-12-10 (Übertrag nach Sprint 6)“ darüber gibt den Stand der ersten Runde wieder:** Wo er Sprint 6 als Sprint von F-15 oder als Bedingung für `done` nennt, gilt Sprint 7. `sprint: 7` und `verifies_sprint_value: acceptance-1` hat die Planung (`sprint-plan`) im selben Schritt geschrieben, in dem sie F-15 in die Liste von Sprint 7 eintrug; acceptance-1 ist der Wertnachweis dieses Sprints. Geltend sind die Abnahmekriterien oben und dieser Abschnitt.

Lauf von `feature-consistency-reviewer@3f4d5935f` gegen den Commit `3f4d5935f`, nur lesend, kein Test gelaufen; Auslöser sind allein die Felder `sprint` (6 → 7) und `verifies_sprint_value` (null → `acceptance-1`). Kein Kriterium ist geändert; die 30 Befunde vom 2026-11-28 hat der Agent auftragsgemäß nicht neu hergeleitet. Feature- und Sprint-Spec hat er diesmal gelesen (`claude-shared/spec/project/feature/en.md`, `…/sprint/en.md`). **Verdikt: keine Blocker.**

**Verweise stimmen in beide Richtungen (belegt).** F-15 (`sprint: 7`, Verifizierer acceptance-1) ↔ Sprint 7 (`features: [F-15]`, `roadmap_items: [R-19]`, `planned`) ↔ R-19 (`target_sprint: 7`, `active`) ↔ Sprint 6 (führt weder F-15 noch R-19) ↔ Sprint 5 (`closed`, datierter Nachtrag). Je Sprint 6 und 7 genau ein Verifizierer (F-30, F-15).

**Keine Regel verletzt (belegt, Spec gelesen).** Beide einschlägigen Regeln hängen am Übergang `ready → in_progress` (`feature/en.md:89`, `sprint/en.md:66`), den F-15 in Sprint 5 hinter sich hat; keine der beiden Specs verlangt, dass ein Feature in `in_progress` in einem aktiven Sprint liegt. Einen Rückweg nach `ready` gibt es nicht (`feature/en.md:87`). Die Spec beschreibt nur den Wechsel des Felds `sprint` von null auf einen Wert, kein Umzielen; sie nennt auch keinen Auslöser, der Sprint 7 befördert, weil F-15 den Übergang `ready → in_progress` nicht mehr durchläuft. Der ausdrückliche Start über `sprint-execute` ist der einzige Weg.

**Was vor `in_progress → done` wahr sein muss (`feature/en.md:90`).** acceptance-1 und -8 abgehakt; ihre Hooks nicht mehr `pending` (für -1 nur `passing`); Sprint 7 `active` oder `review`. Das Letzte setzt voraus, dass Sprint 7 der niedrigste geplante Sprint ist und kein anderer aktiv ist (`sprint/en.md:65-67`): Sprint 6 muss `review`, `closed` oder `cancelled` sein. Der Handlauf kann vorher bestehen; F-15 und R-19 bleiben bis dahin offen.

**Wertsatz von Sprint 7 gegen acceptance-1.** Belegt: Größe, Fotolast, Export und Import deckt das Kriterium wörtlich; „wiederherstellen“ deckte es nur als „danach aktiv“, ohne Vergleich des Inhalts; Plattform-Admin, Testinstallation und Handlauf stehen nur im Hook. Die Planung hat den Wertsatz daraufhin auf „exportieren, importieren, danach aktiv“ eingeengt; acceptance-1 bleibt unverändert.

**Schicksal der sechs Befunde des ersten Laufs.** (1) Nachtrag der Entscheidung: erledigt. (2) „Sprint 5 enthält nur R-19“ bleibt richtiger Verlauf; „Sprint 6 trägt … dieses eine R-19-Feature“ ist überholt. (3) Abschlussbedingung an Sprint 6: ersetzt durch Sprint 7. (4) Hook nennt REQ-056 v1.9: offen, unverändert. (5) Überschneidung mit F-28: unverändert, Begründung im Abschnitt darüber. (6) F-29 bis F-31 ohne Treffer: unverändert.

**Vom Agenten nicht geprüft (nicht belegt).** Runbook DE/EN, `values.yaml`, REQ-056 über die Versionszeile hinaus (auch AK-51), `.github/workflows`; die übrigen Feature-Dateien über ihr Frontmatter hinaus; der Git-Verlauf.

Der Block, der bis zu diesem Lauf im Frontmatter stand, unverändert:

```yaml
consistency_check:
  performed_at: 2026-12-10
  agent_version: feature-consistency-reviewer@8ed73f4c1
  findings:
    - kind: drift
      target: project/features/tenant-archive-size-limits.md:411
      resolution: revisit-after Betreiberentscheidung 2026-12-10 ist in F-15 und Sprint 5 nachgetragen
      evidence: "'ohne bestandenen Handlauf schließt Sprint 5 nicht' (:411); ebenso die Sprint-5-Datei :65-66 und ihr Wertsatz :6 '…bis zu einer Archivgröße von etwa 500 MiB' (Nachweis laut :61-64 nur über F-15 acceptance-1). Im selben Change nachgetragen."
    - kind: drift
      target: project/features/tenant-archive-size-limits.md:401
      resolution: proceed
      evidence: "'Sprint 5 enthält nur R-19' (:401) und der Verweis auf die Sprint-5-Datei (:277) sind datierter Verlauf und bleiben richtig; Sprint 6 trägt R-27 und dieses eine R-19-Feature."
    - kind: drift
      target: project/sprints/0006-kein-giessen-nach-gemessenem-regen.md
      resolution: revisit-after Sprint 6 ist active
      evidence: "in_progress -> done verlangt einen Sprint in active oder review (Feature-Spec §Lifecycle); Sprint 6 ist planned. Ein bestandener Handlauf kann F-15 bis zum Sprintstart nicht schließen. Den Spec-Wortlaut hat der Agent nicht gelesen (spec/project/feature/ fehlt im Repository)."
    - kind: drift
      target: project/features/tenant-archive-size-limits.md:104
      resolution: proceed
      evidence: "Der Hook zu acceptance-8 nennt 'REQ-056 v1.9'; die Spec steht bei Version 1.18 (REQ-056:11). AK-51 (:811) verlangt inzwischen auch die Datensatzprüfung, acceptance-9 und das Risiko (:378) nennen nur Archivleser und Objektprüfung."
    - kind: overlap
      target: F-28
      resolution: proceed
      evidence: "F-28 lässt offen, ob der Mandanten-Export HA-Entitäts-IDs weglässt; kein F-15-Kriterium betrifft REDACTED_FIELDS (tenant_export_engine.py:437-439). Begründung in den Consistency notes."
    - kind: clean
      target: F-29, F-30, F-31
      resolution: proceed
      evidence: "Kein Treffer für tenant_export_service/-engine, REDACTED_FIELDS, values.yaml oder REQ-056 in den drei Dateien."
```

## Risks

- Das Speicherlimit des Workers ist seit der Betreiberentscheidung vom 2026-12-05 3 GiB (REQ-056 v1.10, AK-54). Seit dem Review vom 2026-12-05 prüft das Zurücklesen des Exports die Objekte in Blöcken, ohne sie zu behalten (gemessen +4 MiB statt +203 MiB für 200 MiB Fotos), und der Import ersetzt die Objekte beim Entfernen der Metadaten einzeln statt in einer zweiten Kopie (+203 MiB statt +402 MiB). Der Import hält die Objekte aber weiter einmal im Speicher, dazu die eingelesenen Datensätze (rund das 5,4-Fache ihrer Bytes, an der Lesegrenze von 128 MiB rund 700 MiB). Zwei gleichzeitige Importe an der Grenze mit Datensätzen an der Lesegrenze brauchen rund 2,9 GiB; das fassen die 3 GiB. Was bleibt: Gemessen ist mit synthetischen Archiven, nicht mit dem Handlauf; ein Import mehr als `--concurrency` oder eine größere Importgrenze ohne angehobenes Limit beendet den Worker wieder per OOM (der Chart-Contract fängt Letzteres für die mitgelieferten Werte).
- **Rückleseprüfung deckt nicht alles ab (AK-51).** Der Export prüft seit #3204 (REQ-056 v1.14) Archivleser, Datensatzprüfung (Struktur, Zugehörigkeit, Verweise, Katalogeinträge, Datenmodell) und Objektprüfung des Imports dieser Installation, dazu Prüfsumme und Zeilen der Messwerte (`_require_importable`). Nicht geprüft werden das strenge Dekodieren der Bilder samt Pixelgrenze (`_with_stored_bodies`), das Einspielen der Messwerte in TimescaleDB und alles, was an einer anderen Zielinstallation hängt (Katalog, Datenmodell). Ein `completed`-Export kann deshalb beim Import scheitern, etwa an einem beschädigten älteren Foto; Runbook DE/EN nennen das. (Bis zum 2026-12-26 nannte dieser Punkt die Datensatzprüfung noch als ungeprüft.)
- **Manifestgrenze.** Ein Garten mit sehr vielen kleinen Dateien (geschätzt ab einigen Tausend) lässt sich nicht exportieren, weil `manifest.json` 1 MiB überschreiten würde; bisher gelang der Export, das Archiv war aber nicht importierbar. Das 500-MiB-Ziel gilt für Gärten mit realistischer Fotogröße.
- Wird der Worker beendet oder geräumt (Speicher, `sizeLimit` des `/tmp`-Volumes), endet der Lauf nicht mit „zu groß“, sondern erst nach sechs Stunden über den Stale-Sweep (`tenant_export_service.py:168`, `:1402-1408`). acceptance-4 hält `/tmp` deshalb größer als die Exportgrenze.
- Die Import-Seite berechnet den Hash des Archivs im Browser über die ganze Datei im Speicher (`src/frontend/src/utils/tenantImport.ts:47`); bei 500 MiB kann das auf schwachen Geräten scheitern. Der Handlauf prüft es einmal über die Oberfläche.
- Ein fehlerhaftes Archiv wird nicht mehr in der Upload-Antwort gemeldet, sondern in der Statusanzeige. Bis F-33 die Importliste liefert, sieht der Admin das nur an der Statuskarte des gerade gestarteten Imports.
- `/tmp` von Backend und Worker auf Disk braucht Platz auf dem Knoten für je ein Archiv an der Importgrenze.
- acceptance-9 kann einen Export scheitern lassen, der bisher gelang (etwa ein Garten mit mehr als 250 000 Zeilen in einer Collection); solche Archive wären aber auch bisher nicht importierbar gewesen.
- Zu große Uploads, die Proxy oder Middleware abweisen, hinterlassen keinen Audit-Eintrag (acceptance-10).

## References

- Issue #3140 (Rest von #2138, MT-042), roadmap item R-19
- `project/requirements/tenant-export-import-remainder.md` (R1, R2, R10–R12)
- F-32, F-17, F-33, F-16 und F-34 setzen dieses Feature voraus

## Betreiberentscheidungen 2026-11-27

- Das Speicherlimit des Workers darf für Archive bis etwa 500 MiB dauerhaft auf rund 2 GiB steigen. *(Ersetzt durch die Entscheidung vom 2026-12-05: 3 GiB.)*
- Der Test mit einem Archiv von etwa 500 MiB läuft **nur manuell** (`workflow_dispatch`), weder je Pull Request noch nachts.
- Es gibt nur eine Installation; Mandanten werden nicht zwischen Installationen verschoben. Die Datenschutz-Befunde zum Archiv (Abgleich mit abgeschlossenen Löschungen, `anon_`-Pseudonyme, GPS-Genauigkeit) laufen in einer eigenen Lane und sind kein Teil von R-19.
- #2138 ist geschlossen; der Rest läuft als #3140.
- **Kriterium 4: Option B.** Synchron bleiben Rolle, Größe, Step-up, „Plan vorhanden“ und E-Mail → Konto; alles Übrige läuft asynchron; die Ablehnungsdetails werden am Import-Datensatz gespeichert; die Doku zieht REQ-056 §8.4, AK-34, AK-46 und die Runbook-Tabelle nach (acceptance-5, -6, -8).
- **`/tmp` des Backends liegt auf Disk** (Volume im Helm-Chart) und wird nicht speicherbasiert vergrößert (acceptance-7).
- Sprint 5 enthält nur R-19; Reihenfolge der Umsetzung F-15 → F-32 → F-17 → F-16 (seit der Teilung vom 2026-11-28: F-15 → F-32 → F-17 → F-33 → F-16 → F-34).

## Betreiberentscheidungen 2026-12-05

- **Speicherlimit des Workers 3 GiB** (statt rund 2 GiB, ersetzt die Entscheidung vom 2026-11-27): zwei gleichzeitige Importe an der Importgrenze, gemessen im Review von PR #3196. REQ-056 v1.10 AK-54, acceptance-7, Chart-Contract.
- **Vorfilter der Upload-Grenze bleibt wie gebaut:** Die große Grenze des Import-Pfads bekommt nur ein von dieser Installation signiertes Zugriffstoken mit Plattform-Admin-Angabe, auch abgelaufen bis zur Lebensdauer eines Refresh-Tokens — ein abgelaufenes Token bekommt so `401` und die Erneuerung statt eines irreführenden `413`.

## Betreiberentscheidungen 2026-11-28

- **`/tmp` des Workers kommt auch auf Disk**, wie beim Backend (acceptance-4, acceptance-7).
- **Der Handlauf mit rund 500 MiB ist verpflichtend.** Der Hook zu acceptance-1 darf nur mit `passing` schließen, nie mit `skipped`; ohne bestandenen Handlauf schließt Sprint 5 nicht.

Dritte Runde am selben Tag:

- **C — Früh abgelehnte Uploads werden auditiert, als Teil von F-15.** Rolle, Größe und fehlende oder fehlgeschlagene Bestätigung schreiben künftig einen Audit-Eintrag mit dem Grund (acceptance-10). Damit stimmt die Aussage aus D1, solche Ablehnungen stünden „nur im Audit“; die Grenze (413 vor der Route, unangemeldete Anfrage) nennt das Kriterium.

Vierte Runde am selben Tag:

- **E — Sprintwert:** „samt Sensor-Historie im Rahmen der Aufbewahrungsfristen“. Für F-15 ändert sich nichts; der Handlauf bleibt Pflicht.

## Offene Betreiberentscheidungen (Re-run 2026-11-27)

- **Kriterium 4 — was bleibt synchron, wenn nur noch der Worker das Archiv prüft?** Heute lehnt `request_import` ein fehlerhaftes Archiv in der Upload-Antwort ab und speichert nichts (`tenant_export_service.py:773-786`; REQ-056 §8.4 Schritt 6 `:384`, AK-34 `:680`, AK-46 `:687`). An dieser Prüfung hängen die Mitgliederzuordnung (`:962-968`), die Kontingent- und die Katalogprüfung sowie der Audit-Eintrag `refused:<Code>`. Der Import-Datensatz hält bei einem Fehlschlag nur den Code und die fehlenden Katalogeinträge (`_fail_import :1100-1111`), nicht die betroffenen Zeilen.
  - **Option A — Kriterium 4 nach F-17 verschieben:** Kriterium 1 ist gefährdet, weil das Backend ein 500-MiB-Archiv im Request prüfen müsste.
  - **Option B (empfohlen) — Kriterium 4 bleibt und benennt die Grenze:** Synchron bleiben Rolle, Größe, Step-up, „Plan vorhanden“ und E-Mail → Konto; alles Übrige wird asynchron. Die Ablehnungsdetails werden am Import-Datensatz gespeichert; Kriterium 5 zieht §8.4, AK-34, AK-46 und die Runbook-Tabelle (`:117-131`) nach.
  - **Ohne Übergangslösung — F-15 und F-17 im selben Sprint ohne Zwischenrelease:** Die zeilengenaue Meldung `IMPORT_MEMBER_NOT_FOUND` fehlt der Oberfläche dann nie in einem ausgelieferten Stand; beide Features sind aneinander gebunden.
  - **Entschieden 2026-11-27: Option B.** Umgesetzt in acceptance-5 und -6; acceptance-8 zieht die Spec nach.
- **Kriterium 4 — `/tmp` des Backends.** Heute sind `backend-tmp` und `celery-worker-tmp` speicherbasiert mit 64 Mi (`helm/kamerplanter/values.yaml:2468-2482`) und zählen gegen das Limit von 2 Gi (`:1022`, `:1662`). Für 500 MiB muss `backend-tmp` auf über 513 Mi wachsen.
  - **Speicherbasiert lassen:** Der Halbsatz „das Speicherlimit des Backends wächst nicht“ gilt nur dem Wert nach; der Upload belegt bis zu einem Viertel des Limits.
  - **`/tmp` auf Disk legen:** Der Arbeitsspeicher bleibt frei; das Chart braucht ein Volume mit Platz auf dem Knoten.
  - **Entschieden 2026-11-27: `/tmp` des Backends auf Disk legen** (acceptance-7). Für den Worker siehe „Offene Punkte“.

## Betreiberentscheidungen 2026-12-10 (dritte Runde)

- **Der Wertsatz von Sprint 7 ist bestätigt:** „Plattform-Admins exportieren einen fotolastigen Garten von rund 500 MiB und importieren das Archiv wieder; der importierte Garten ist danach aktiv – belegt durch einen Handlauf mit den mitgelieferten Helm-Werten.“ acceptance-1 bleibt der Wertnachweis und unverändert.

Im selben Change, ohne Betreiber: Der Hook zu acceptance-8 nannte „REQ-056 v1.9“; die Spec steht bei v1.18 (`REQ-056:11`). Der Hook nennt jetzt den Stand v1.18. Kein Kriterium ist geändert; ein Konsistenzlauf ist dafür nicht nötig (Hook-Text, kein Kernwortlaut). Offen bleibt im Review zu acceptance-8, ob acceptance-9 und das Risiko „Rückleseprüfung“ die mit v1.14 erweiterte Datensatzprüfung nennen müssen.

## Betreiberentscheidungen 2026-12-10 (vierte Runde)

- **Start von Sprint 7.** Wenn der Handlauf terminiert ist, wird Sprint 7 von Hand auf `active` gesetzt, mit einem datierten Vermerk der Abweichung von der Sprint-Spec (sie kennt als Start nur `ready → in_progress`, und F-15 ist seit Sprint 5 `in_progress`). Das ist der vereinbarte Weg; Einzelheiten in der Sprint-Datei. Kein Kriterium ist geändert.

## Review zu acceptance-8 (2026-12-26)

Review von Runbook, `values.yaml`-Kommentar und REQ-056 gegen den Code auf develop `dfe529137` (Lauf `backlog-delivery-orchestrate` 2026-12-26, Branch `docs/f15-runbook-spec-review`). Es lief kein Test; jede Aussage stammt aus dem Lesen der genannten Stelle. Geändert ist nur Text.

**Maßstab (Code, Pfade unter `src/backend/app/`).** Importgrenze = min(`TENANT_IMPORT_MAX_UPLOAD_MB`, `UPLOAD_SPOOL_BUDGET_MB` − 1) MiB (`common/dependencies.py:1731-1740`; Defaults 512 und 52, `config/settings.py:496`, `:1375`; Chart 512 und 565 an Backend und Worker, `helm/kamerplanter/values.yaml:961-964`, `:1640-1641`). Exportgrenze = min(Kontingent + 10 %, Importgrenze), ENOSPC → `too_large` (`domain/services/tenant_export_service.py:616-626`, `:647-658`). Rücklesen mit Archivleser, Datensatz-, Objekt- und Dokumentprüfung, sonst `not_importable` mit `failure_detail` und `failure_entries` (`:660-669`, `:728-750`). `manifest.json` höchstens 1 MiB (`domain/engines/tenant_export_engine.py:1003`, `:1263-1267`). Upload synchron: Person, Rolle, Größe, Step-up, Objektspeicher; alles Übrige im Worker (`tenant_export_service.py:934-1001`, `:1559-1600`). Audit `refused:<Code>` (`:1164-1185`, `:1237-1245`; `api/v1/tenant_exports/router.py:158-185`). `/tmp` auf Disk 1Gi und 1536Mi, Speicherlimits 2Gi und 3Gi (`values.yaml:2512-2535`, `:1057`, `:1705`), Edge 513m (`src/frontend/nginx.conf:98-99`), Chart-Contract (`scripts/ci/assert_chart_contracts.sh`, #3140-Block).

**Matrix (Thema × Text, nach den Korrekturen).**

| Thema | Runbook DE | Runbook EN | `values.yaml`-Kommentar | REQ-056 |
|---|---|---|---|---|
| neue Grenze (512 MiB, Budget 565, Compose rund 51) | richtig | richtig | richtig | richtig (§8.3, §13.6, AK-49 um den Vorfilter aus v1.10 ergänzt) |
| Exportregel, `too_large`, `not_importable` | richtig (Rücklesen der Messwerte ergänzt) | richtig (ebenso) | richtig (um Datensatz-, Objekt- und Dokumentprüfung ergänzt) | richtig (AK-44; AK-51 präzisiert; §13.3 `storage_key` statt `attachment_key`) |
| Zahl der Dateien, `manifest.json` 1 MiB | richtig | richtig | richtig | richtig (§8.3, AK-51) |
| synchron und asynchron | richtig | richtig | nicht Gegenstand des Charts | richtig (§8.4 Schritt 6, AK-34, AK-46, AK-52; §8.4 „Bestätigung“ korrigiert) |
| Audit früher Ablehnungen | richtig (Hash-Ausnahme ergänzt) | richtig (ebenso) | nicht Gegenstand des Charts | richtig (§8.4, AK-53: Hash-Ausnahme ergänzt) |
| gemeinsam anzuhebende Ressourcen | richtig | richtig | richtig | richtig (§8.3 „Mitgelieferte Helm-Werte“, AK-54) |

**Korrekturen.**

- **REQ-056 v1.20.** §8.4 „Bestätigung“ sagte, ohne eigene Bestätigung sehe ein Plattform-Admin „keine Herkunft“; seit F-33 nennt die Antwort sie jedem Plattform-Admin (`api/v1/tenant_exports/schemas.py:142-188`, §13.5 sagte es schon). §8.4 „Audit früher Ablehnungen“ und AK-53 sagten „jeweils mit dem SHA-256“; die Ablehnung wegen fehlender Rolle und die Größenablehnung des Uploads nennen keinen Hash (`tenant_export_service.py:960-967`, `:1244`; `router.py:179`; gepinnt von `TestEarlyRefusalsAreAudited`). AK-51 sagte „Messwerte ausgenommen“, obwohl das Rücklesen seit v1.16 Prüfsumme und Zeilen von `timeseries/readings.csv` prüft. AK-49 nannte den Vorfilter aus v1.10 nicht. §13.3 führte `attachment_key`; das Modell hält `storage_key`, `counts`, `started_at`, `updated_at` (`domain/models/tenant_export.py:100-127`).
- **Runbook DE/EN.** Der Kasten am Seitenanfang hieß „Noch nicht implementiert“, beschreibt aber die umgesetzte Oberfläche (Export-Tab, Import-Seite, Importliste, Messwerte); er ist jetzt ein Hinweis „Wo du Export und Import findest“. Der Absatz zum Sicherheitsprotokoll nennt die Einträge ohne SHA-256. Der Kasten zur Rückleseprüfung nennt, was sie von den Messwerten prüft.
- **`values.yaml`.** Nur der Kommentar: `not_importable` kommt auch aus der Datensatz-, Objekt- und Dokumentprüfung.

**acceptance-9 und AK-51.** AK-51 verlangt seit v1.14 mehr, als acceptance-9 nennt (Archivleser und Objektprüfung). Der Wortlaut von acceptance-9 bleibt: Er ist wahr und nur enger als der Code, und ein geänderter Kernwortlaut eines abgehakten Kriteriums verlangte einen Konsistenzlauf. Nachgezogen sind sein Hook (Testklasse der Datensatzprüfung) und das Risiko „Rückleseprüfung“, das die Datensatzprüfung noch als ungeprüft führte.

**Nicht geprüft.** Die übrigen Abschnitte des Runbooks über die sechs Themen hinaus (Messwerte beim Import, Importliste, Handlauf) nur, soweit die Themen sie berühren; `docs/*/reference/environment-variables.md`; der Satz „in dieselbe oder in eine andere Installation“ am Seitenanfang (Betreiberentscheidung „eine Installation“, als Spec-Pflege vermerkt im Lauf vom 2026-11-27).

## Offene Punkte (Stand 2026-11-28)

Keine offene Betreiberentscheidung blockiert F-15.

- **Soll die Grenze von 1 MiB für `manifest.json` steigen?** Festgelegt ist: nein, der Export lehnt ab (`not_importable`). Wer Gärten mit vielen Tausend Dateien exportieren will, braucht eine höhere Grenze und den Nachweis, dass der Leser ein größeres Manifest sicher verarbeitet. Blockiert niemanden; die Schätzung „rund 150 Byte je Eintrag“ ist nicht gemessen.
