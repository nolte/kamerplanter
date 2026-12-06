# Exporting and importing a tenant (runbook)

A tenant export saves **one** garden (tenant) as an archive without touching the whole database. An import brings such an archive back as a **new** tenant — into the same or into another Kamerplanter installation. Use it to restore a single garden, to move it from a shared to its own installation, or to save it before its final deletion.

This page is for operators and platform admins. Backing up the whole installation is covered in [Backup & Restore](backup-restore.md).

!!! warning "Not yet implemented"
    You start an export in the garden settings (**Export** tab) and an import as a platform admin in **Platform administration** via **Open import** ("Import a garden" card) (internal reference: REQ-056 §15). You enter the member mapping by hand: the keys are in `members.jsonl` inside the archive, the page does not read the archive. There is no list of earlier imports yet; the import key is in the page address. Sensor readings from TimescaleDB are in the archive, but the import does not load them yet. <!-- REQ-056 / Issue #2138 -->

---

## What the archive holds — and what it does not

The archive is a ZIP file in the format `kamerplanter-tenant-export/1`. It holds everything deleting the tenant would remove — minus a fixed list of exclusions, which the archive itself names with their reasons (`manifest.json`, field `excluded`).

| Part | Content |
|---|---|
| `manifest.json` | format, the source's migration level, creation time, a random source id, row count and SHA-256 checksum per file, the list of exclusions |
| `tenant.json` | the garden's name, short name, description and settings |
| `collections/<name>.jsonl` | every record of the garden: sites, plants, runs, diary, tasks, tanks, sensors, harvest and treatment records, own species, cultivars, fertilizers, substrates and the rest |
| `edges/<name>.jsonl` | the links between these records and to global catalogue entries (species, families, pests …) |
| `members.jsonl` | per member: internal account id, display name, role, additional permissions, join date — **no** e-mail address |
| `objects/…` | the originals of the photos and attachments; previews are rendered again on first view after the import |
| `timeseries/readings.csv` | only with TimescaleDB and only when the garden has readings: the garden's sensor readings — raw values of the last 90 days and the hourly and daily values as far as they are still kept (column `series`: `raw`, `hourly`, `daily`) |

**Readings in the archive:** `timeseries/readings.csv` is a CSV file with a header row, one row per reading or per hourly or daily value. The columns are listed in `manifest.json` under `timeseries.readings.columns`; an empty cell means "no value". A text that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet does not run it as a formula. The file counts as part of the archive like any other: its checksum is in the manifest, the signature covers it, and it counts against the export's size limit. The import does **not** load it — it only checks that the manifest lists it and reports how many rows it skipped (`not_imported:timeseries/readings.csv`). Without TimescaleDB (`TIMESCALEDB_ENABLED=false`) the file is missing; the archive is still complete.

**Not** in the archive: accounts and credentials, sessions, API keys, invitations, encrypted integration credentials (AI providers, InvenTree), the Home Assistant entity grants, the security log and the other audit logs, notifications, iCal subscriptions, AI conversations and caches, plot assignments, export requests and recognition vectors.

!!! info "The archive contains personal data"
    Site coordinates, diary texts and the members' photos are part of it. Store the archive accordingly and delete it as soon as you no longer need it. Inside Kamerplanter it can be downloaded for 72 hours (`RETENTION_EXPORT_FILE_RETENTION_HOURS`); after that the installation deletes it.

---

## Exporting a garden

### Who may export

- A member with the **lead** role and the **management** permission, while the garden is active or scheduled for deletion.
- A **platform admin** in every state but deleted — also for a suspended or orphaned garden.

Both confirm with their own password (or, without a local password, with a fresh sign-in or an e-mail code). An API key or a service account can neither export nor list or download an archive. At most one export runs per garden at a time, and at most `TENANT_EXPORTS_PER_DAY` exports (default `3`) can be requested within 24 hours — failed ones count. With every export, all members with the management permission get an e-mail, and the security log records `tenant_export_requested`.

### Steps

1. Request the export:

    ```bash
    curl -X POST https://<your-instance>/api/v1/tenants/<slug>/exports \
      -H "Authorization: Bearer <access-token>" \
      -H "Content-Type: application/json" \
      -d '{"current_password": "<your password>"}'
    ```

    As a platform admin: `POST /api/v1/admin/platform/tenants/<tenant-key>/exports`. The answer is `202` with the export's key (`key`) and `status: pending`.

2. Wait until `status` is `completed`:

    ```bash
    curl https://<your-instance>/api/v1/tenants/<slug>/exports \
      -H "Authorization: Bearer <access-token>"
    ```

    The export runs in the background on the `bulk` queue. For large gardens this takes a few minutes. `failed` means the export wrote no archive. `failure_reason` names the reason:

    - `too_large`: the archive would be larger than the export limit — the garden's storage quota plus 10 %, but at most this installation's import limit (`TENANT_IMPORT_MAX_UPLOAD_MB`, 512 MiB with the Helm values). This keeps every archive importable, also with an unlimited storage quota. A full worker `/tmp` ends this way too.
    - `not_importable`: the archive would have kept to the size, but the import would refuse it — because `manifest.json` would grow above 1 MiB with very many files, for example, or a file would hold more rows than the import reads. `failure_detail` names the violated limit, `failure_entries` the files concerned. See [Archive size and /tmp](#archive-size-and-tmp).

3. Download the archive (only the person who requested the export):

    ```bash
    curl -o garden.zip https://<your-instance>/api/v1/tenants/<slug>/exports/<export-key>/download \
      -H "Authorization: Bearer <access-token>"
    ```

    The security log records every download (`tenant_export_downloaded`).

### Signature

Your installation signs every archive it writes (`manifest.json`, field `signature`). On import into the **same** installation the import reports `verified: true`: the archive is exactly the one written here. An archive from another installation, an unsigned one or one changed after export is imported with `verified: false` — its content is then only as trustworthy as the person who handed it to you. The signing key comes from `TENANT_EXPORT_SIGNING_SECRET`; when that is empty it is derived from `JWT_SECRET_KEY` as before (see [Signing key](#signing-key)).

!!! warning "Not in the archive"
    The keys of integrations (for example the OpenWeatherMap key of a weather source) are removed from the archive. Set them up again in the target installation.

---

## Importing an archive (platform admin)

An import **always creates a new garden**. It never merges into an existing one, and every record gets a new internal id — so an archive cannot overwrite a record of another garden.

### Preparation

- **Map the members:** the archive knows the members only by their old internal id (`user_key` in `members.jsonl`). For every member who should be part of the new garden, you name the e-mail address of an **existing** account in the target installation (it must be **active** — the import refuses a deactivated account) **and the role and permissions** that person gets. The roles recorded in the archive are only a hint; the import takes yours. Unmapped members are dropped; entries they wrote then carry the pseudonym `_anonymized`.
- **Owner:** the new garden belongs to the longest-serving mapped member you gave lead and management — with exactly the permissions you give them (give only `management` and they do not also get `technical`). If there is none, it belongs to you with both permissions until you hand it over; this way every imported garden has someone who can manage it. In both cases the security log names you as the one who created every membership.
- **Catalogue:** the target installation needs every global catalogue entry the archive points at (species, families, pests …). If one is missing, the import ends `failed` with the list and writes nothing. Exception: a bed's template or substrate that is in neither the archive nor the catalogue does not make the import fail — the import clears that reference on the bed and imports the bed without a template or substrate.

### Steps

```bash
curl -X POST https://<your-instance>/api/v1/admin/platform/tenant-imports \
  -H "Authorization: Bearer <access-token>" \
  -F "archive=@garden.zip" \
  -F 'member_mapping={"<old user_key>": {"email": "anna@example.com", "role": "lead", "admin_scopes": ["management"]}}' \
  -F "current_password=<your password>"
```

Optionally `-F "plan_key=<plan>"` picks the new garden's plan; otherwise it gets the default plan. Your confirmation is bound to this file: if you confirm with a fresh sign-in token instead of the password, request it for the target `archive:<the first 32 hex digits of the file's SHA-256>` (`sha256sum garden.zip | cut -c1-32`). The answer is `202` with the import's key. At that point only what is settled without opening the archive has been checked (see [When the import refuses](#when-the-import-refuses)); the background process checks the archive itself. So `verified` (see [Signature](#signature)) is only known after that check and is `null` until then.

While the import writes, the new garden has the state **importing**: nobody can open it yet, and the memberships only become active at the end. Read its state and, at the end, the report (counts per kind of record, no contents; above zero also `nulled_references`, the number of references the import had to clear) like this:

```bash
curl https://<your-instance>/api/v1/admin/platform/tenant-imports/<import-key> \
  -H "Authorization: Bearer <access-token>"
```

Like the import itself, you read its state only signed in as a person, not with an API key (`403`).

`completed` names the new garden in `target_tenant_key`. The security log records `tenant_import_requested` and `tenant_imported` as well as every membership created. A refused or failed import is in it too, as `tenant_import_requested` with its outcome (`refused:<code>`, `failed:<code>`, `cleanup_pending:<code>`) and the archive's SHA-256, so you can trace who tried which archive. That includes uploads refused early: a missing platform-admin role (`refused:FORBIDDEN`), an archive that is too large (`refused:PAYLOAD_TOO_LARGE`) and a missing, wrong or locked confirmation (for example `refused:UNAUTHORIZED`, `refused:STEP_UP_LOCKED`) are logged with your account. `refused:FORBIDDEN` is recorded per account at most as often as `RATE_LIMIT_TENANT_IMPORT` admits imports (10 per hour by default); further attempts in the same window are still refused but no longer logged. Requests without a sign-in leave no entry, and neither do uploads that the proxy or the backend already turns away with `413` for their size, before an account is known.

### When the import refuses

The import checks in two stages. **On upload** the backend checks only what is settled without opening the archive: if it refuses, it stores neither the archive nor an import record, and you get the answer at once.

| Answer on upload | Meaning | What you do |
|---|---|---|
| `401` / `429 STEP_UP_LOCKED` | the confirmation is missing, wrong or locked after too many failed attempts | confirm with your own password (or a token or code for exactly this file); wait after a lock |
| `403` | you are no platform admin, or the request comes with an API key | upload signed in as a platform admin |
| `413` | larger than the import's upload limit — `TENANT_IMPORT_MAX_UPLOAD_MB`, but at most `UPLOAD_SPOOL_BUDGET_MB` (see [Archive size and /tmp](#archive-size-and-tmp)) | raise both limits together or reduce the garden |
| `422 IMPORT_MEMBER_NOT_FOUND` | a mapping names no existing, active account, an account twice or an invalid role; `details` names the rows concerned (old id) | correct the mapping |
| `422 VALIDATION_ERROR` | the chosen plan does not exist, or the installation has no file storage | correct `plan_key`; set up storage |
| `429` | more than `RATE_LIMIT_TENANT_IMPORT` import requests | try again later |

The backend accepts every other archive with `202` — a damaged one too. **In the background** the worker then checks the archive. If it finds a fault, the import ends `failed` without a garden being created, and the uploaded archive is deleted. The status query (and the status card on the import page) names the code in `failure_reason` and up to 200 affected entries in `failure_entries` — identifiers from the archive such as catalogue and member keys, file paths with their stated type, or a record and its field, never the content of a record or a file.

This check includes the **document check**: the worker holds every record of the archive against this installation's data model before it creates the garden — as the import would write it: with new keys and rewritten references. A reference to a record the archive lacks would be cleared on the way; when the field is required (a feeding's plant, for example), the worker refuses instead of writing a record the application cannot open later. If one of the data models of a record type does not accept a record — a value outside the allowed list (a failure cause or a bed's soil hazard, for example), a missing required field or a wrong type —, it refuses the whole archive. The same holds for the details of the garden itself in `tenant.json`: if name, short name or settings are missing or they (or the description) have the wrong type, the import no longer puts in a default but refuses. An archive this installation exported unchanged passes the check, also when its records lack fields introduced later. **Edges** (links between records) are exempt: they have no data model and stay under the rules for importable edges and their ends only. Fields a data model does not know are not checked. For a large archive the check lengthens the background check; the import keeps reporting its progress meanwhile, so the retention job does not end it as abandoned.

| `failure_reason` | Meaning | What you do |
|---|---|---|
| `IMPORT_FORMAT_UNSUPPORTED` | no ZIP file, an unknown format, too many or too large files, an archive that would unpack too large (a file compressed more than 100-fold, more than 250,000 records in one file or 1,000,000 in all, more than 128 MiB of records or 1 GiB in all, a line above 1 MiB or more than 5,000,000 JSON values in all), a `manifest.json` above 1 MiB, a record that does not belong to the archived garden, a file of a type this installation does not accept (SVG for example), or the archive comes from a newer installation | use an archive Kamerplanter wrote; update the target installation |
| `IMPORT_CHECKSUM_MISMATCH` | a file in the archive does not match the checksum in `manifest.json` or is missing — the archive is damaged | use an undamaged copy |
| `IMPORT_UNDECLARED_REFERENCE` | the archive holds a reference field this installation does not know | bring both installations to the same version |
| `IMPORT_MISSING_CATALOG_ENTRIES` | catalogue entries are missing (other than a bed's template and substrate, whose reference the import clears); `failure_entries` lists them | complete the target's catalogue (check the seed level) |
| `IMPORT_MEMBER_NOT_FOUND` | a mapping names an old id that is no member of the archive | correct the mapping and start the import again |
| `IMPORT_DOCUMENT_INVALID` | a record does not match this installation's data model, or `tenant.json` has no name, no short name, no settings or a value of the wrong type; `failure_entries` names each finding as `<record type>/<key>: <field>` (for example `locations/l1: soil_hazards[0].hazard`) or `tenant.json: <field>` — the import never names the refused value | export the garden again in the source installation and import the unchanged archive; the import does not repair an archive edited by hand. An archive from an older installation whose values no longer exist cannot be imported at present |
| `MEMBER_LIMIT_REACHED` | the target plan admits fewer members than the new garden would have — every mapped account and the owner count (if you confirm no member as lead with management, that is you) | map fewer members or choose a plan with more members (`plan_key`) |
| `STORAGE_QUOTA_EXCEEDED` | the archive's files are larger than the target plan's storage quota (counted as in a running garden: each file once) | choose a plan with more storage |
| `PHOTO_QUOTA_EXCEEDED` | a plant in the archive has more gallery photos than the target plan admits per plant; `failure_entries` names it | choose a plan with more photos per plant |

If the import fails only while writing, it removes everything it created so far — first the records it knows of, then through the regular garden deletion everything that belongs to the new garden (a write whose outcome was unclear included), along with every file under its storage path — and reports `failed`. The import checks the target plan's quotas in its run, before it creates the garden: if the plan does not hold the archive (also when somebody lowered it after the upload), it ends `failed` with the dimension's code (`MEMBER_LIMIT_REACHED`, for example) without having written anything. If that removal does not fully succeed (the database is unreachable for a moment, for example), it reports `cleanup_pending`: the half garden stays in the state **importing** and so unreachable, `target_tenant_key` names it, and the next hourly retention job deletes it through the regular garden deletion; the import then reads `failed`. If its run dies (a worker restart, for example), the hourly retention job deletes the half garden through the regular garden deletion after six hours without progress and reports `failed` with `IMPORT_ABANDONED`. No half garden is left behind; only the log entries of the memberships it created stay as proof.

!!! info "The checksums are no proof of origin"
    The checksums in `manifest.json` only reveal a damaged archive: whoever changes a file can recompute them. Whether an archive comes unchanged from your installation is told only by `verified`.

!!! warning "Restoring beside the original that still exists"
    If you import an archive into the **same** installation while the original garden still exists, the import fails on own species with the same scientific name (the database allows each name once) and is rolled back completely. For a single-garden restore the original is usually lost anyway; otherwise delete it first or import into another installation.

---

## Settings

| Variable | Default | Effect |
|---|---|---|
| `TENANT_EXPORTS_PER_DAY` | `3` | exports per garden in 24 hours |
| `TENANT_IMPORT_MAX_UPLOAD_MB` | `512` | largest archive in MiB an import accepts — applies to the import route only, at most up to `UPLOAD_SPOOL_BUDGET_MB` − 1; whatever it is set to, an archive may unpack to at most 1 GiB (readings not counted). Also the upper bound of every export: backend **and** worker need the same value |
| `UPLOAD_SPOOL_BUDGET_MB` | `52` (Helm chart: `565`) | the budget all concurrent uploads share in the backend's `/tmp`; the chart computes `importMaxUploadMb` + 1 + `max(52, maxFileSizeMb + 1)` |
| `TENANT_EXPORT_SIGNING_SECRET` | empty | the secret archives are signed and checked with (at least 32 characters); empty = derived from `JWT_SECRET_KEY` |
| `RATE_LIMIT_TENANT_IMPORT` | `10/hour` | import requests per account |
| `RETENTION_EXPORT_FILE_RETENTION_HOURS` | `72` | how long an archive stays downloadable (also applies to the personal data export) |

### Archive size and /tmp

With the shipped Helm values archives up to **512 MiB** get through, export and import alike. Two limits apply:

- **The size:** the import route has its **own** upload limit, `TENANT_IMPORT_MAX_UPLOAD_MB` plus 1 MiB for the form data; every other upload stays at `STORAGE_MAX_FILE_SIZE_MB` plus 1 MiB. An export stops at the same limit at the latest with `too_large` (with a smaller storage quota already at the quota plus 10 %), so every archive can be imported again.
- **The number of files:** `manifest.json` holds one entry per file of the archive and may be at most 1 MiB. That is enough for an estimated few thousand files (not measured yet; the manual run below records the manifest's size). A garden with very many small files therefore cannot be exported even below 512 MiB: the export ends `not_importable`, and `failure_detail` names the limit. The same holds for the import's other reading limits (rows per file, unpacked size, compression ratio …, see [When the import refuses](#when-the-import-refuses)) — an export reports `completed` only when this installation's archive reader and object check would accept the archive.

!!! warning "What the export's read-back does not cover"
    The export reads its finished archive back with the import's archive reader (sizes, number of files, checksums, rows, nesting) and checks every file as the import does (belongs to an attachment, admitted file type, size per file). It does **not** run the import's structure and content validation of the records (the document check against the data model included) or decode the images: on import every JPEG, PNG and WEBP is decoded strictly, rewritten without metadata and checked against the pixel limit. An export that reports `completed` can therefore still fail to import — for example on a damaged older photo (`IMPORT_FORMAT_UNSUPPORTED`, "not a readable image of its stated type") on a record the target installation's data model does not accept (`IMPORT_DOCUMENT_INVALID`), or on catalogue entries the target installation lacks.

The backend writes the upload into its `/tmp` before it checks who is asking; so it additionally caps the import limit at `UPLOAD_SPOOL_BUDGET_MB` (the budget all concurrent uploads share in `/tmp`) and logs `upload_route_ceiling_lowered_to_spool_budget` at start when it does. The chart sets the budget to the import limit + 1 MiB + the budget of all other uploads (565 MiB with the defaults), so it does not lower the limit. The worker writes the archive on export and reads it on import through a temporary file (in `/tmp` from 32 MiB). In the chart both `/tmp` live **on the node's disk**, not in memory:

| Resource | Chart value | Sizing |
|---|---|---|
| `persistence.backend-tmp.sizeLimit` | `1Gi` | larger than `UPLOAD_SPOOL_BUDGET_MB` |
| `persistence.celery-worker-tmp.sizeLimit` | `1536Mi` | two concurrent runs (`--concurrency=2`) each at the import limit plus one object (`maxFileSizeMb`) of overshoot |
| memory limit of the backend | `2Gi` | unchanged |
| memory limit of the worker | `3Gi` | two concurrent imports at the import limit, see below; with `celeryWorkers.dedicatedQueues` the worker copies inherit the value |

**The worker's memory.** The export writes the files into the archive one by one and checks them in chunks when it reads the archive back, without keeping them (measured: +4 MiB for 200 MiB of photos). The **import** holds the archive's files in memory once (measured: +203 MiB for 200 MiB of photos; removing the metadata replaces them one by one, without a second copy), plus the parsed records — about 5.4 times their bytes (measured: +316 MiB for 59 MiB of JSONL), so about 700 MiB at the reading limit of 128 MiB; the export's read-back parses the records the same way. One run at the limit therefore needs up to the import limit + 700 MiB. The worker runs two tasks at once (`--concurrency=2`), and both may be imports: 2 × (512 + 700) + 512 MiB for the worker's processes = 2936 MiB, hence the limit of `3Gi`. The request (`requests`) stays at 512 MiB — a garden's records are normally a few MiB. If the limit is too small, Kubernetes kills the worker for lack of memory; the task is lost, and the hourly retention job ends the import only after six hours with `IMPORT_ABANDONED`.

The node needs free disk space for that. When an `emptyDir` exceeds its `sizeLimit`, Kubernetes evicts the pod instead of telling the process "no space"; the run then only ends after six hours through the hourly retention job. That is why `/tmp` is sized larger than the limit at which the export stops with `too_large` first. If the file system still reports "no space" (a full disk, Docker Compose), the export ends with `too_large` as well.

For archives up to N MiB raise **together**:

1. `tenantExport.importMaxUploadMb: N` (sets `TENANT_IMPORT_MAX_UPLOAD_MB` on backend and worker and the limits of the frontend nginx and the ingress for exactly this path; the spool budget grows with it).
2. `persistence.backend-tmp.sizeLimit` above the new budget (the chart cannot compute `sizeLimit` from values).
3. `persistence.celery-worker-tmp.sizeLimit` to at least 2 × (N + `maxFileSizeMb` + 1) MiB.
4. The worker's memory limit (`controllers.celery-worker.containers.main.resources.limits.memory`; with `celeryWorkers.dedicatedQueues` that of `celery-worker-bulk`) to at least 2 × (N + 700) + 512 MiB (see "The worker's memory"). Above 1 GiB unpacked the import accepts nothing anyway.

While a large import uploads, it occupies the shared budget; the rest of the budget (52 MiB) stays free for other uploads. If those run short too, they wait up to `UPLOAD_SPOOL_WAIT_SECONDS` and then get `503`. Plan large imports outside peak hours. The backend checks the platform-admin role and the confirmation after the upload. Before that, only a request whose access token this installation signed and that claims platform-admin rights gets the import path's large limit; every other request — without a sign-in, with a member's token or an API key — keeps the general upload limit there (`STORAGE_MAX_FILE_SIZE_MB` + 1 MiB). An admin token that has just expired is enough for the limit; the route then answers `401` and the interface renews the sign-in.

!!! note "Why an expired admin token gets the large limit"
    The limit is decided before the backend reads the upload — that is, before it can check the sign-in. The interface renews the access token (15 minutes) only when a request fails with `401`. If the token expires while the browser computes the SHA-256 of a large archive, the upload would otherwise get `413` naming a size the archive does not have, and would not be retried. So all that counts here is that this installation signed the token, that it claims platform-admin rights and that it is at most as old as a refresh token (`refresh_token_expire_days`, 30 days). Such a token opens only the size limit, never the route: the backend checks the platform-admin role and the confirmation afterwards as always. Tokens signed elsewhere, member tokens and older tokens keep the general limit. Operator decision of 2026-12-05. The import page computes the archive's SHA-256 in the browser over the whole file; at about 500 MiB the device needs the memory for that.

Docker Compose: the frontend image's nginx lets 513 MiB through on the import path; the effective limit there is set by the backend's `TENANT_IMPORT_MAX_UPLOAD_MB` and `UPLOAD_SPOOL_BUDGET_MB` (default 52, so about 51 MiB). Set both on backend **and** worker, or the export stops at another limit than the import accepts.

### Manual run with about 500 MiB { #manual-run-with-about-500-mib }

Whether an archive of about 500 MiB gets through with the shipped values only a run against a real installation shows; it runs by hand, never per pull request or nightly. Proceed like this:

1. **Installation:** a test installation with the shipped Helm values — no overrides for `tenantExport`, `persistence.backend-tmp`, `persistence.celery-worker-tmp` or the resources of backend and worker. Because an import beside the original fails on own species (see above), you need a second ArangoDB database as the target, a source garden without own species, or you delete the source garden before the import.
2. **Create the source garden:** a garden with a few plants and **a few hundred photos of about 1 MiB each**, about 500 MiB together. At most `STORAGE_MAX_PHOTOS_PER_INSTANCE` photos are allowed per plant (default 50), so spread them over at least ten plants. Photos that hardly compress can be generated like this:

    ```bash
    python3 -c 'import os,sys
    from PIL import Image
    for i in range(int(sys.argv[1])):
        Image.frombytes("RGB",(1024,1024),os.urandom(1024*1024*3)).save(f"photo-{i:04d}.jpg",quality=95)' 520
    ```

    and uploaded per plant (at most `RATE_LIMIT_UPLOAD` = 30 a minute):

    ```bash
    for f in photo-0*.jpg; do
      curl -sf -X POST "https://<instance>/api/v1/t/<slug>/plant-instances/<plant-key>/photos" \
        -H "Authorization: Bearer <access-token>" -F "file=@${f};type=image/jpeg" >/dev/null
      sleep 2
    done
    ```

3. **Export** (section [Steps](#steps)) and wait for `completed`; note `size_bytes`. If it ends `too_large` or `not_importable`, the run has **not** passed — note `failure_detail`.
4. **Measure:** download the archive and evaluate it. The script counts every file of the archive (everything a photo contributes), measures `manifest.json` against its 1 MiB limit and checks the archive with the import's archive reader:

    ```bash
    cd src/backend && uv run python -m scripts.measure_tenant_archive /path/to/garden.zip
    ```

5. **Import:** once through the **admin page** (Platform administration › Open import), so that the SHA-256 in the browser runs at this size as well. Wait until the status card shows `completed` and open the new garden: it must be **active**.
6. **Check the pods:** no backend or worker pod may have been restarted, evicted or killed for lack of memory:

    ```bash
    kubectl -n <namespace> get pods -l app.kubernetes.io/instance=kamerplanter
    kubectl -n <namespace> get events --field-selector reason=Evicted
    kubectl -n <namespace> describe pod <worker-pod> | grep -A3 "Last State"
    ```

    `RESTARTS` must be unchanged for backend and worker, no `Evicted`, no `OOMKilled`.
7. **Record the result:** archive size, number of files, size of `manifest.json`, duration of export and import and the result of step 6. The run counts as **passed** only when export and import report `completed`, the garden is active and step 6 shows nothing — a skipped run does not count.

### Signing key

Without `TENANT_EXPORT_SIGNING_SECRET` the signing key is derived from `JWT_SECRET_KEY`. If you rotate that secret, older archives import as unverified (`verified: false`); they can still be imported.

With a secret of its own, the archive signature and the sign-in tokens no longer hang on the same key: rotating the JWT secret leaves archives verified, and someone who knows the JWT secret cannot forge a verified archive. Create it with `openssl rand -hex 32` (at least 32 characters, or the backend does not start) and put it into the Kubernetes Secret:

```bash
kubectl -n <namespace> patch secret kamerplanter-secrets --type merge \
  -p "{\"stringData\": {\"TENANT_EXPORT_SIGNING_SECRET\": \"$(openssl rand -hex 32)\"}}"
kubectl -n <namespace> rollout restart deploy/kamerplanter-backend deploy/kamerplanter-celery-worker
```

With `celeryWorkers.dedicatedQueues: true` also restart `deploy/kamerplanter-celery-worker-bulk` — export and import run there. The backend (checks imports) and the Celery worker (signs exports) read the key `TENANT_EXPORT_SIGNING_SECRET` from the Secret named by `tenantExport.signingSecret.secretName` (default `kamerplanter-secrets`, filled from your secret store with External Secrets). If the key is not there, the derivation from `JWT_SECRET_KEY` stays. To keep the secret apart, name a Secret of its own: `tenantExport.signingSecret.secretName: kp-archive-signing`. When you set it for the first time or rotate it, the archives written before read as unverified — export a garden you are moving again afterwards. Never put it into `values.yaml`.

---

## See also

- [Backup & Restore](backup-restore.md)
- [Platform administration](../user-guide/admin.md)
- [Environment variables](../reference/environment-variables.md)
