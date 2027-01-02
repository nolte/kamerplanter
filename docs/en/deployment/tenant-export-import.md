# Exporting and importing a tenant (runbook)

A tenant export saves **one** garden (tenant) as an archive without touching the whole database. An import brings such an archive back as a **new** tenant — into the same or into another Kamerplanter installation. Use it to restore a single garden, to move it from a shared to its own installation, or to save it before its final deletion.

!!! danger "Older archives can no longer be used – export your gardens again"
    The import refuses archives in the format `kamerplanter-tenant-export/1` with `IMPORT_FORMAT_OUTDATED`, even in the installation that wrote them. They name catalogue entries (species, phases, pests …) only by internal keys, and a key means another entry elsewhere. An old archive cannot be converted. **Export every garden again whose archive you keep.** If a garden exists only as an old archive, import it **before** the update with the previous version and export it again after the update. <!-- REQ-056 §8.4 / Issue #3393 -->

This page is for operators and platform admins. Backing up the whole installation is covered in [Backup & Restore](backup-restore.md).

!!! info "Where to find export and import"
    You start an export in the garden settings (**Export** tab) and an import as a platform admin in **Platform administration** via **Open import** ("Import a garden" card) (internal reference: REQ-056 §15). After the pre-check the page shows you the archive's members, and you map them there. Earlier imports are in the [import list](#import-list). The import loads the sensor readings within your installation's retention periods — raw readings, hourly and daily values (see [Readings on import](#readings-on-import)). <!-- REQ-056 / Issue #2138, #3140 -->

---

## What the archive holds — and what it does not

The archive is a ZIP file in the format `kamerplanter-tenant-export/2`. It holds everything deleting the tenant would remove — minus a fixed list of exclusions, which the archive itself names with their reasons (`manifest.json`, field `excluded`).

| Part | Content |
|---|---|
| `manifest.json` | format, the source's migration level, creation time, a random source id, row count and SHA-256 checksum per file, the list of exclusions |
| `tenant.json` | the garden's name, short name, description and settings |
| `collections/<name>.jsonl` | every record of the garden: sites, plants, runs, diary, tasks, tanks, sensors, harvest and treatment records, own species, cultivars, fertilizers, substrates and the rest |
| `edges/<name>.jsonl` | the links between these records and to global catalogue entries (species, families, pests …) |
| `members.jsonl` | per member: internal account id, display name, role, additional permissions, join date — **no** e-mail address |
| `catalogue.jsonl` | the name of every shared catalogue entry these records refer to; the import finds it by that name |
| `objects/…` | the originals of the photos and attachments; previews are rendered again on first view after the import |
| `timeseries/readings.csv` | only with TimescaleDB and only when the garden has readings: the garden's sensor readings — raw values of the last 90 days and the hourly and daily values as far as they are still kept (column `series`: `raw`, `hourly`, `daily`) |

**Readings in the archive:** `timeseries/readings.csv` is a CSV file with a header row, one row per reading or per hourly or daily value. The columns are listed in `manifest.json` under `timeseries.readings.columns`; an empty cell means "no value". A text that starts with `=`, `+`, `-` or `@` gets a leading `'`, so a spreadsheet does not run it as a formula. The file counts as part of the archive like any other: its checksum is in the manifest, the signature covers it, and it counts against the export's size limit. Export and import read it through once: the checksum, the header and every row must be right, otherwise the pre-check already refuses with `IMPORT_CHECKSUM_MISMATCH` or `IMPORT_FORMAT_UNSUPPORTED`. What the import loads from it is under [Readings on import](#readings-on-import). Without TimescaleDB (`TIMESCALEDB_ENABLED=false`) the file is missing; the archive is still complete.

**Not** in the archive: accounts and credentials, sessions, API keys, invitations, encrypted integration credentials (AI providers, InvenTree), linked accounts at other services, the Home Assistant entity grants, the security log and the other audit logs, notifications, iCal subscriptions, AI conversations and caches, plot assignments, export requests and recognition vectors. Your own phase targets for another garden's species are left out as well when nothing else in your garden refers to it; they are not counted. The same holds for links to such a species or cultivar; the export list names their number.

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
    - `not_importable`: the archive would have kept to the size, but the import would refuse it — because `manifest.json` would grow above 1 MiB with very many files, for example, a file would hold more rows than the import reads, or a stored record no longer matches the data model. `failure_detail` names the violated limit, `failure_entries` the files or records concerned (`plant_instances/<key>: <field>`, never the value). See [Archive size and /tmp](#archive-size-and-tmp).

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

    The event index of the plants (`plant_events`) is missing as well: it is derived from watering logs, diary, phases and the other entries, and those are in the archive. After the import a background task rebuilds it from them, with the origin “Added later”. Moves between slots and entries that cannot be assigned to a plant for certain do not come back.

    Plant profiles travel along, but visible in their own garden only: after the import you choose the visibility again, once there is more than one. When the address is taken in the target installation, the profile gets it with a random ending. Former addresses, the secret part of a link, and deleted and suspended profiles are not in the archive, nor is the block of a plant. The profile of a plant you had removed from the garden arrives archived. Profile photo and title image stay set when their photo belongs to this plant in the archive; otherwise the field is empty. The rules for what a profile shows by itself travel along. Events released one by one do not: after the import all of them are visible in the garden only.

---

## Importing an archive (platform admin)

An import **always creates a new garden**. It never merges into an existing one, and every record gets a new internal id — so an archive cannot overwrite a record of another garden.

The import runs in three steps, and only the last one creates the garden:

1. **Upload and pre-check:** you upload the archive and confirm yourself while doing so. The background process checks the archive and then shows you a preview: the origin (name and short name of the archived garden), the signature and the members with display name, previous role and permissions.
2. **Confirm:** every platform admin sees the origin; you see the members' names only while your own confirmation of this archive is at most one hour old. Whoever uploaded has already confirmed with the upload; every other platform admin confirms the archive themselves.
3. **Start:** you map the members to existing accounts, choose the plan and start — within 24 hours of the upload. Only now is the garden created.

Below the upload the import page shows the list of all pre-checks and imports (see [The import list](#import-list)).

!!! info "Change for anyone calling the API directly"
    You no longer send the mapping (`member_mapping`) and the plan (`plan_key`) with the upload, but with the start (`POST /api/v1/admin/platform/tenant-imports/<import-key>/start`, as JSON). An upload that still sends either field gets `422 VALIDATION_ERROR` with a pointer to the start route. A script that so far only uploaded and waited for `completed` must also start after the pre-check — otherwise no garden is created, and the pre-checked import expires (see [How long a pre-checked import waits](#pre-check-wait)).

### Moving a garden to another installation { #moving }

1. **Bring both installations to the same version.** The import accepts no archive from a newer installation.
2. **Export in the source** (see [Exporting a garden](#exporting-a-garden)). If the export list warns about catalogue entries, settle those first and export again.
3. **Upload in the target and wait for the pre-check.** The import finds shared catalogue entries by their name. If something is missing or a name is taken twice, the import page names every entry with its reason and the next step (see [Settling catalogue entries](#settling-catalogue-entries)). Nothing has been taken over then.
4. **Settle and upload again** until the pre-check passes. Then map the members and start.
5. **Look at the new garden, and only then delete the old one.** Until then the old garden is your only complete copy.

No installation accepts an archive from a version that did not name its catalogue entries yet, not even the one that wrote it (`IMPORT_FORMAT_OUTDATED`). Export the garden again in that case.

### Preparation

- **Map the members:** the archive knows the members only by their old internal id (`user_key` in `members.jsonl`); the preview shows them to you with their display names. For every member who should be part of the new garden, you name at the start the e-mail address of an **existing** account in the target installation (it must be **active** — the import refuses a deactivated account) **and the role and permissions** that person gets. The import page pre-selects role and permissions from the archive; only what you confirm at the start is granted. Unmapped members are dropped — the page marks them _Will be pseudonymised_ before the start —, and entries they wrote then carry the pseudonym `_anonymized`.
- **Owner:** the new garden belongs to the longest-serving mapped member you gave lead and management — with exactly the permissions you give them (give only `management` and they do not also get `technical`). If there is none, it belongs to the admin who **starts** the import, with both permissions, until they hand it over; this way every imported garden has someone who can manage it. In both cases the security log names the starting admin as the one who created every membership.
- **Catalogue:** the target installation needs every shared catalogue entry the archive points at (species, families, pests …) under the same name. The import looks for the name, never for the key; letter case and blanks at the ends do not count. If an entry is missing or its name is taken more than once, the pre-check already ends `failed` with the list and writes nothing. The import never changes the shared catalogue: create missing entries yourself. Only the name is compared. If a nutrient plan of the target has the same name, its values apply there.
- **Species and cultivars of another garden:** if another garden shared a species or cultivar with you, the import looks for it in the shared catalogue of the target. It never creates a share.
- **Control profiles:** a [control profile](../reference/api-reference.md#phasengebundene-profile) travels with its species, like your own climate and light targets. If the species belongs to another garden, the profile only travels if something else in your garden refers to it as well, for example a plant. Otherwise, and for a deleted species, the profile is missing from the archive; the export still completes and counts it under `counts` as `skipped:phase_control_profiles`.
- **Your own species:** they travel with everything they grow by: life cycle, growth phases, climate and nutrient targets, transition rules and harvest indicators. Plants, phase histories and harvest observations then point at the entries that came along. Every scientific name can be used once per installation. If the target has it already, in the catalogue or in a garden, the pre-check refuses (`IMPORT_SPECIES_ALREADY_EXISTS`) and names the species. A transition rule into a phase that is not the garden's is missing from the archive and counts under `counts` as `skipped:phase_transition_rules`. So is a phase the app shows only at a shared species although it names a life cycle of the garden (`skipped:growth_phases`). Links of your garden whose other end does not travel count as `omitted_edges`. What another garden does with a species you shared is not counted. The import leaves out links between fish and own species (`compatible_fish_plant`, `incompatible_fish_plant`); they are in `report` under `nulled_references`. The reason `own_species` remains for older archives: export the garden again in that case. It also remains for a shared catalogue entry that hangs on an own species, such as a cultivar without a garden; then change the reference in the source garden. <!-- REQ-056 §8.3 / F-62 / Issue #3393 -->
- **References to an origin:** a bed's template or substrate that is neither in the archive nor found exactly once in the catalogue does not make the import fail — the import clears that reference on the bed and imports the bed without a template or substrate. The same holds for what a nutrient plan, a workflow or a task template was copied from: the entry stays, the reference goes, and the report counts it in `nulled_references`. If you deleted a fertilizer in the source, the export already clears its reference in care log, feeding, watering and tank entries; the amounts stay, and the export list names the number. The import names a fertilizer that only the target installation lacks, and refuses. For templates and nutrient plans this applies only as far as it does not concern the [past](#past).

### Step by step

**1. Upload.** On the import page (Platform administration › **Open import**) you pick the archive and select **Upload and check**. Through the API:

```bash
curl -X POST https://<your-instance>/api/v1/admin/platform/tenant-imports \
  -H "Authorization: Bearer <access-token>" \
  -F "archive=@garden.zip" \
  -F "current_password=<your password>"
```

Your confirmation is bound to this file: if you confirm with a code or a fresh sign-in token instead of the password, request it for the target `archive:<the first 32 hex digits of the file's SHA-256>` (`sha256sum garden.zip | cut -c1-32`). The answer is `202` with the import's key (`key`), `status: pending` and `verified: null`. At that point only what is settled without opening the archive has been checked (see [When the import refuses](#when-the-import-refuses)); there is no garden yet.

**2. Wait for the pre-check.** Read the state like this:

```bash
curl https://<your-instance>/api/v1/admin/platform/tenant-imports/<import-key> \
  -H "Authorization: Bearer <access-token>"
```

The import page polls the state itself and shows the preview as soon as the check is done. Like the import itself, you read its state only signed in as a person, not with an API key (`403`). `status` takes these values:

| `status` | Meaning |
|---|---|
| `pending` | uploaded, the pre-check has not begun |
| `validating` | the pre-check is running |
| `awaiting_start` | the pre-check passed, `verified` is settled (see [Signature](#signature)), and the import waits for your start — at most 24 hours from the upload; the uploaded archive stays stored until then. After a failed run the import is back here, then with `failure_reason` |
| `queued` | started, waiting for the background process to take it over |
| `running` | the run is working; `phase` names the step: `validating` (checking archive, accounts and role again) or `writing` (the new garden is being written) |
| `completed` | done; `target_tenant_key` names the new garden |
| `failed` | the pre-check refused, the stored archive could no longer be read, or the pre-check or a run went six hours without progress; the archive is deleted |
| `expired` | the import was not started within 24 hours of the upload; archive and member list are deleted, it can no longer be started (see [How long a pre-checked import waits](#pre-check-wait)) |
| `cleanup_pending` | a failed run left a half garden that the hourly retention job is deleting |

**3. Confirm if needed.** The answer names the origin (`source_name`, `source_slug`) to every platform admin once the pre-check has read it — like the import list. It names the members (`members`) only if your own confirmation of this archive is at most one hour old (`members_visible: true`; `confirmed_until` names its end). Otherwise you see the state, the origin, the signature and the number of members (`member_count`), but no names. Whoever uploaded is confirmed for one hour. After that — or as another platform admin — you confirm the archive yourself, without the file: on the import page with **Confirm archive**, through the API like this:

```bash
curl -X POST https://<your-instance>/api/v1/admin/platform/tenant-imports/<import-key>/confirm \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"current_password": "<your password>"}'
```

If you have no password (you sign in only through a provider), request a code for the action `tenant_import` and the target the import names in `step_up_target` (`POST /api/v1/users/me/step-up-code` with `{"action": "tenant_import", "target": "<step_up_target>"}`), and send it as `step_up_code`. The confirmation holds for one hour, only for you and only for this archive; it confirms no other admin. You can confirm while the pre-check runs or the import waits for its start, otherwise you get `409 IMPORT_NOT_STARTABLE`. A confirmation does not extend the 24-hour period.

**4. Start.** The import page shows one row per member: enter the e-mail address (leaving it empty means _Will be pseudonymised_), check role and permissions, choose the plan and select **Start import** — without a new confirmation and without a new upload. Through the API:

```bash
curl -X POST https://<your-instance>/api/v1/admin/platform/tenant-imports/<import-key>/start \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"member_mapping": {"<old user_key>": {"email": "anna@example.com", "role": "lead", "admin_scopes": ["management"]}}, "plan_key": "<plan>"}'
```

The old ids for `member_mapping` are in the answer under `members[].user_key`. Without `plan_key` the garden gets the default plan. The answer is `202` with `status: queued`, followed by `running`. From the start on you are the **acting admin** of this import: you are in the security log of the run and become the owner if no mapped member gets lead with management. Whoever uploaded stays in the record as `requested_by_user_key`; `started_by_user_key` names you.

While the import writes, the new garden has the state **importing**: nobody can open it yet, and the memberships only become active at the end. At the end the same status query gives the report (counts per kind of record, no contents; above zero also `nulled_references`, the number of references the import had to clear). `completed` names the new garden in `target_tenant_key`; the import then deletes member list and confirmations from the record, as well as the uploaded archive. The origin stays for the import list until the record is deleted.

The security log records every step as `tenant_import_requested` with the acting account and the archive's SHA-256, never with a name from the archive (only refusals for a missing platform-admin role and an upload that is too large carry no SHA-256: they fall before the backend reads the archive or the import record): `accepted` (upload), `confirmed`, `started`, `failed:<code>` and `cleanup_pending:<code>`, plus `tenant_imported` and every membership created. Refusals are in it too (`refused:<code>`), so you can trace who tried which archive — on upload a missing platform-admin role (`refused:FORBIDDEN`), an archive that is too large (`refused:PAYLOAD_TOO_LARGE`) or a missing, wrong or locked confirmation (for example `refused:UNAUTHORIZED`, `refused:STEP_UP_LOCKED`), on confirm and start every refusal from the tables below. `refused:FORBIDDEN` is recorded per account at most as often as `RATE_LIMIT_TENANT_IMPORT` admits import requests (10 per hour by default, shared by upload, confirm and start); further attempts in the same window are still refused but no longer logged. Requests without a sign-in leave no entry, and neither do uploads that the proxy or the backend already turns away with `413` for their size, before an account is known.

### Readings on import { #readings-on-import }

If the target installation has TimescaleDB, the import loads the readings from `timeseries/readings.csv` after the records and before the garden is released — the **raw readings** and the archived **hourly and daily values** — and maps them to the new garden's sensors. The import list shows this step as the phase _readings_. The file is read from the stored archive, never held in memory as a whole; only the archive's size limit applies to it, not the row limits of the records.

- **Raw readings:** every raw reading from the first full hour inside your installation's raw retention on is loaded (90 days by default; what counts is the database's configured retention policy).
- **Cut-off:** from a cut-off on, the import computes the hourly and daily values from the new raw readings. The cut-off is the earliest start of a day (UTC) after the day of the archive's first raw reading and at least one day inside the raw retention, but no later than today. The hours before it — for a young garden its first, partial day — come from the archive: the source built them from the whole day. The import leaves the last hour and the current and previous day to the database's regular refresh, as for freshly recorded readings; their hourly and daily values appear with its usual delay.
- **Not loaded and counted:** raw readings before the first full hour of the retention (`skipped:readings:raw:before_cutoff`) and raw readings of a sensor that is not in the archive (`skipped:readings:raw:unknown_sensor`). Only when they occur, the report also names: raw readings without a finite number (`NaN`, infinity; `skipped:readings:raw:not_finite`), raw readings more than five minutes in the future (`skipped:readings:raw:in_future`) and — if your raw retention is shorter than two days — every raw reading (`skipped:readings:raw:retention_too_short`); the garden is then imported without its reading history.
- **Older hourly and daily values:** what lies before the cut-off comes from the archived hourly and daily values, as far as your installation's retention reaches (default: hourly values 2 years, daily values 5 years; what counts are the configured retention policies):

    | Period (newest first) | Hourly values | Daily values |
    |---|---|---|
    | from the cut-off on | computed from the loaded raw readings | computed from the hourly values |
    | from the day daily values are computed from | as in the archive | computed from the hourly values |
    | from the first day of the hourly retention | as in the archive | as in the archive |
    | from the daily values' cut-off (one day after the first full day of their retention) | not loaded | as in the archive |
    | older | not loaded | not loaded |

    The import computes daily values from the first day on which your garden has complete hourly values after the import: from the day after the first day of the archive's hourly values (at the earliest the day after the first day of the hourly retention) or from the cut-off, whichever is earlier. Raw readings before the cut-off do not count: the import computes no hourly values from them. Before that it writes the archive's daily values.

    The import writes the values "as in the archive" directly into the tables in which TimescaleDB keeps the hourly and daily values. It has values recomputed only from the cut-off (hourly values) and from the day daily values are computed from — **never** earlier: the raw readings or hourly values of many gardens are gone there, and a recompute would delete their values. The database's regular refresh does not touch the written values; they last as long as the rest of your installation's history.
- **Overlap:** where a later recompute can still reach the written values — for example because someone deletes a sensor whose raw readings lie there, or another garden is imported —, the import writes the level below as well: raw readings from the first hour of the raw retention on, hourly values on the first day of the hourly retention too. Such a recompute then builds the same values instead of deleting the written ones.
- **Not loaded and counted** per series (`hourly`, `daily`): values before the start of their level (`skipped:readings:hourly:before_cutoff`, `skipped:readings:daily:before_cutoff`) and values of a sensor that is not in the archive (`…:unknown_sensor`). Only when they occur, the report also names written values without a finite number (`…:not_finite`; a value your installation computes itself counts as computed), values more than five minutes in the future (`…:in_future`), values the archive names twice, which the import therefore writes once (`…:duplicate`), values the database's regular refresh will soon recompute itself and for which the archive lacks the level below (`…:in_refresh_window` — for example hourly values of the last two or three hours from an archive without raw readings; written, they would be deleted then), and — if one of the three retentions is shorter than two days — every hourly and daily value (`…:retention_too_short`). The import reads the daily retention only when the archive holds daily values; a retention policy on `sensor_daily` with `drop_created_before` therefore fails only such an import.
- **Report:** `readings:raw`, `readings:hourly` and `readings:daily` are the raw readings, hourly and daily values loaded. `rebuilt:readings:hourly` and `rebuilt:readings:daily` count the archived values the import did not write because your installation computes them from the loaded data itself. The status card counts only the loaded values and the records as written, not the skipped, recomputed or unloaded rows.
- **If the aggregates look different:** if the archive holds hourly or daily values, the import checks before the first reading that they lie in TimescaleDB the way it writes them (columns and types, bucketing by whole UTC hours and days, and that queries read only stored values, `materialized_only`). If that differs — for example after a TimescaleDB upgrade or if you switched `materialized_only` — the import ends with `IMPORT_FAILED` before it writes a reading, and the garden is rolled back. The worker log then has `timescale_aggregate_layout_mismatch` with the reason. An archive with raw readings only is not checked.
- **Without TimescaleDB** the import still succeeds; the report names the rows it passed over as `skipped:no_timeseries_database:timeseries/readings.csv`.
- **Failure:** if the import fails after writing readings, the rollback or the hourly clean-up run removes them with the half garden — raw readings, hourly and daily values, the older ones written directly included. They have nothing recomputed earlier than the import itself would (from the cut-off, or from the day daily values are computed from), so other gardens' values stay untouched, including those an earlier import wrote directly.

!!! warning "No recompute by hand over old periods"
    If you run `refresh_continuous_aggregate` by hand over a period older than the raw retention — for example `CALL refresh_continuous_aggregate('sensor_hourly', NULL, NULL)` —, TimescaleDB recomputes every garden's hourly values there from raw readings that no longer exist, and deletes them: the loaded ones as well as every garden's own older history. The same holds for daily values beyond the hourly retention. This is independent of the import; a lock against it is planned. <!-- Issue #3172 -->

!!! info "Where loaded values stay unprotected"
    Values written directly for which the archive lacks the level below disappear as soon as a later recompute reaches them — triggered for example by **deleting a sensor or a whole garden** of any tenant with values in that period, or by another import. This concerns:

    - **Hourly values** between the start of your raw retention and the archive's first raw reading, if the source kept raw readings shorter than your installation (for an archive without any raw readings, every hourly value of the last 90 days). They stay unprotected until your raw retention has passed over them.
    - **Daily values** between the start of your hourly retention and the first day of the archive's hourly values, if the source kept hourly values shorter. With 250 instead of 730 days that is about 480 days, and each of them stays unprotected until it leaves your hourly retention. If you later delete a garden with more than a year of hourly values, the delete recomputes the days of those hourly values — the loaded daily values on such days are lost. For an archive without any hourly values the period reaches up to the cut-off (about 640 days).

!!! info "Deleting recomputes only its own period — in the background"
    When you delete a sensor or a garden, Kamerplanter removes its raw readings, hourly and daily values and, in the same step, records the deleted period in TimescaleDB (table `aggregate_refresh_outbox`). A background job (`catch_up_aggregate_refreshes`, every 5 minutes) recomputes the hourly and daily values of exactly that period, within the retention periods in force then and without the latest hour and the current and previous day, which the database refreshes itself. Deleting a sensor does not wait for it. Rollback and sweep of a failed import try it at once; if that does not succeed, the background job takes over.

    **Nothing is caught up while an import writes readings.** The import writes raw readings page by page; a recompute between two pages would build an hour from part of its raw readings, and the import then skips the hourly value from the archive. This holds for the catch-up after a delete as much as for a second import's own recompute. So the import holds a lock in TimescaleDB for its whole readings phase, one import at a time: **several imports write their readings one after the other.** A waiting import stays alive (its heartbeat goes on) and fails after an hour of waiting (`tenant_import.readings_lock_wait_exceeded`). It computes its cut-off dates only once it holds the lock — that is, from the time after the wait. If the import loses the lock on the way — its connection idles and can die, for example at an idle timeout or a firewall — it fails (`tenant_import.readings_lock_lost`) and is rolled back; start it again then. Neither the background job nor the immediate recompute after a failed import waits for the lock: they leave their entries for the next run (`aggregate_refresh_catch_up_deferred`, after a failed import `aggregate_refresh_drain_deferred`). That also happens while another run recomputes any entry. If imports follow each other without a gap, the catch-up waits until there is one. If an import's worker dies, the database releases the lock with its connection. A recompute after the import (delete → import → catch-up) gives the same values, because all raw readings are there by then. TimescaleDB's own runs (the refresh policies) take no lock; what they built from the import's data between two pages, the import recomputes for the last hours and days at the end of its readings phase.

    If the recompute fails, `aggregate_refresh_after_change_failed` (with the period) and `aggregate_refresh_pending_failed` (with the attempt count) are in the worker log. The period stays stored and is retried on a later run; other gardens' values are not lost. A run takes at most 50 entries, each at most once, and first those never tried, then the one not tried for the longest time — entries that keep failing do not hold up newer ones. From the fifth failed attempt on, each further one logs `aggregate_refresh_pending_stuck` (warning). Failed entries are **never discarded**: there is no dead-letter store; they stay until they succeed or you delete them. You see open entries in the TimescaleDB database with

    ```sql
    SELECT id, created_at, attempt_count, interrupted_count, last_attempt_at, last_error,
           hourly_start, hourly_end, daily_start, daily_end
    FROM aggregate_refresh_outbox
    ORDER BY attempt_count DESC, id;
    ```

    If an entry is stuck (its attempt count keeps rising), fix the cause in `last_error` — for example a retention policy without `drop_after` — instead of running `refresh_continuous_aggregate` by hand over a wider period; the next run then catches the entry up. If a run reaches its time limit (30 minutes), Kamerplanter cancels the running recompute in the database, counts an interruption on the entry (`interrupted_count`, log `aggregate_refresh_pending_interrupted`), not a failed attempt, and the next run carries on. When the same entry is interrupted a second time, the log says `aggregate_refresh_pending_stuck` with reason `time_limit`: its recompute takes longer than the time limit and so never succeeds — check the size of its period and the database load then. The same holds when a garden's erasure reaches its time limit during the immediate recompute after a failed import: the entry counts an interruption, the erasure is recorded as an open attempt and completed by the next run, and the background job catches the entry up.

!!! warning "When updating to this version: start the backend (API) first"
    Only the backend (API) creates the table `aggregate_refresh_outbox` at start-up (TimescaleDB migration 004), not the worker. If a worker of the new version runs before the backend has started once, every deletion of readings in the worker (for example a garden's erasure) fails with `UndefinedTable` and is rolled back completely — nothing is lost, the deletion is retried later — and the background job `catch_up_aggregate_refreshes` reports `UndefinedTable` on every run. Both stop once the backend has started. With the Helm chart, backend and worker start together; you can ignore the messages of the first minutes. During a rolling update, an import on a worker of the old version writes without the lock while a worker of the new version already catches up: let running imports finish before the update and start none during it.

### When the import refuses

The import checks in four stages: on upload, in the pre-check, at the start and once more in the run.

**On upload** the backend checks only what is settled without opening the archive. If it refuses, it stores neither the archive nor an import record, and you get the answer at once. The one exception is `503 IMPORT_STORAGE`: an import record with `failed` and `IMPORT_STORAGE` then stays in the list, which nobody can confirm or start.

| Answer on upload | Meaning | What you do |
|---|---|---|
| `401` / `429 STEP_UP_LOCKED` | the confirmation is missing, wrong or locked after too many failed attempts | confirm with your own password (or a token or code for exactly this file); wait after a lock |
| `403` | you are no platform admin, or the request comes with an API key | upload signed in as a platform admin |
| `413` | larger than the import's upload limit — `TENANT_IMPORT_MAX_UPLOAD_MB`, but at most `UPLOAD_SPOOL_BUDGET_MB` (see [Archive size and /tmp](#archive-size-and-tmp)) | raise both limits together or reduce the garden |
| `422 VALIDATION_ERROR` | the upload still sends `member_mapping` or `plan_key`, or the installation has no file storage | send mapping and plan only with the start; set up storage |
| `503 IMPORT_STORAGE` | the file storage did not take the archive (because it was unreachable, for example); the import ends `failed` with `IMPORT_STORAGE`, nothing is stored | check the file storage, then upload the archive again |
| `429` | more than `RATE_LIMIT_TENANT_IMPORT` import requests | try again later |

The backend accepts every other archive with `202` — a damaged one too. **In the pre-check** the worker then checks the archive. If it finds a fault, the import ends `failed` without a garden being created, and the uploaded archive is deleted. The status query (and the status card on the import page) names the code in `failure_reason` and up to 200 affected entries in `failure_entries` — identifiers from the archive such as catalogue and member keys, file paths with their stated type, or a record and its field, never the content of a record or a file.

This check includes the **document check**: the worker holds every record of the archive against this installation's data model before it creates the garden — as the import would write it: with new keys and rewritten references. A reference to a record the archive lacks would be cleared on the way; when the field is required (a feeding's plant, for example), the worker refuses instead of writing a record the application cannot open later. If one of the data models of a record type does not accept a record — a value outside the allowed list (a failure cause or a bed's soil hazard, for example), a missing required field or a wrong type —, it refuses the whole archive. The same holds for the details of the garden itself in `tenant.json`: if name, short name or settings are missing or they (or the description) have the wrong type, the import no longer puts in a default but refuses. An archive this installation exported unchanged passes the check, also when its records lack fields introduced later. **Edges** (links between records) are exempt: they have no data model and stay under the rules for importable edges and their ends only. Fields a data model does not know are not checked. For a large archive the pre-check takes correspondingly longer; the import keeps reporting its progress meanwhile, so the retention job does not end it as abandoned.

| `failure_reason` of the pre-check | Meaning | What you do |
|---|---|---|
| `IMPORT_FORMAT_UNSUPPORTED` | no ZIP file, an unknown format, too many or too large files, an archive that would unpack too large (a file compressed more than 100-fold, more than 250,000 records in one file or 1,000,000 in all, more than 128 MiB of records or 1 GiB in all, a line above 1 MiB or more than 5,000,000 JSON values in all), a `manifest.json` above 1 MiB, a record that does not belong to the archived garden, a file of a type this installation does not accept (SVG for example), a photo whose file name is reserved for a preview (`…_t512.webp`), or the archive comes from a newer installation | use an archive Kamerplanter wrote; update the target installation |
| `IMPORT_CHECKSUM_MISMATCH` | a file in the archive does not match the checksum in `manifest.json` or is missing — the archive is damaged | use an undamaged copy |
| `IMPORT_UNDECLARED_REFERENCE` | the archive holds a reference field this installation does not know | bring both installations to the same version |
| `IMPORT_FORMAT_OUTDATED` | an archive of an older version: it does not name its catalogue entries, or it lacks the life cycle of one of the garden's own species | export the garden again in the source. An archive that was pre-checked before the update ends this way at its start as well; the upload is deleted |
| `IMPORT_MISSING_CATALOG_ENTRIES` | catalogue entries are missing under their name (other than the [references the import clears](#preparation)); `failure_entries` lists the names, `catalogue_refusals` the reasons | see [Settling catalogue entries](#settling-catalogue-entries) |
| `IMPORT_AMBIGUOUS_CATALOG_ENTRIES` | the name of an entry is taken more than once in the target (`ambiguous`) or in the source (`ambiguous_in_source`), or the entry was renamed and another one has its old name now (`name_reused`) | settle the duplicates: in the target, then upload again; in the source, then export again; for `name_reused` rename or remove the other entry and upload again |
| `IMPORT_SPECIES_ALREADY_EXISTS` | one of the garden's own species has a scientific name that already exists here (`already_exists`); the message does not say whose the existing species is | if the archive comes from a garden that still exists here, import it into another installation. If it is another species, rename it in the source and export again |
| `IMPORT_DOCUMENT_INVALID` | a record does not match this installation's data model, or `tenant.json` has no name, no short name, no settings or a value of the wrong type; `failure_entries` names each finding as `<record type>/<key>: <field>` (for example `locations/l1: soil_hazards[0].hazard`) or `tenant.json: <field>` — the import never names the refused value | export the garden again in the source installation and import the unchanged archive; the import does not repair an archive edited by hand. An archive from an older installation whose values no longer exist cannot be imported at present |
| `IMPORT_STORAGE` | the uploaded archive could no longer be read from the file storage | check the file storage, upload the archive again |
| `IMPORT_ABANDONED` | the pre-check or a run went six hours without progress (after a worker restart, for example) | upload the archive again |

#### Settling catalogue entries { #settling-catalogue-entries }

When the import fails on catalogue entries, the import page names each of them, with its reason and the number of your garden's records that refer to it. At most 200 entries are kept; if there are more, the total is stated. Nothing has been taken over.

| Message | Reason in `catalogue_refusals` | What you do |
|---|---|---|
| missing here | `missing` | Depends on the catalogue, see [What helps against a missing entry](#missing-entry) |
| missing here, with the offer to generate care plans | `missing` with `care_plan` | Click **Generate the missing care plan** and upload the archive again |
| name taken more than once here | `ambiguous` | Rename or remove one of the entries under **Platform administration > Duplicate catalogue entries**, then upload the archive again |
| name taken more than once in the source | `ambiguous_in_source` | Settle the entries in the source and export the garden again |
| name now belongs to another entry here | `name_reused` | Rename or remove the other entry, then upload the archive again |
| belongs to a species of the garden's own and does not travel | `own_species` | Export the garden again if the archive is older; otherwise change the reference in the source garden (see [Preparation](#preparation)) |
| has no name in the source | `unnamed` | Name the entry in the source and export the garden again |
| already exists here | `already_exists` | Import into an installation without this species. If it is another species, rename it in the source and export again |

The page shows entries without a name only as a number per catalogue and reason, with the sum of the records that refer to them.

##### What helps against a missing entry { #missing-entry }

The import looks at the shared catalogue only. Species, cultivars, substrates, fertilizers, nutrient plans and templates you create always belong to your garden, even if you are a platform admin. That is why they do not help the import.

| What is missing | What helps |
|---|---|
| Plant family, pest, disease, treatment, activity, phase, phase sequence, life cycle, growth phase | Create the entry with exactly this name as a platform admin and upload the archive again |
| Location type, harvest indicator | Update this installation. If somebody created the entry in the source, create it as a platform admin through the API (`POST /api/v1/location-types`, `POST /api/v1/admin/harvest-indicators`); there is no form |
| Species, cultivar, substrate, fertilizer | Update this installation. If the shared entry merely has another name here, rename it as a platform admin. Otherwise there is currently no way |
| Beneficial, fish species, hardiness zone, overwintering template, starter kit, data source, bed template | Update this installation. Otherwise there is currently no way |
| Workflow template, workflow phase, task template | Update this installation if the source is newer. Otherwise the way on is in the source: complete the tasks made from this template that are still open there, or delete them. This includes skipped ones; skip started ones before deleting them. Deleted tasks are gone for good. If you still need them, duplicate the template first and assign your copy: it belongs to the garden and travels. If a task template or bed template of your own names the entry, change it. Do not delete completed tasks, they [do not hold up the import](#past). Export the garden again after that |
| Nutrient plan | Update this installation if the source is newer. Otherwise clone the plan in the source, assign the clone to every plant and active run that uses the old one, remove the old one from finished runs and removed plants, and enter the clone for your own species that have the old one as their default. Export the garden again after that. Watering and tank entries [do not hold up the import](#past) |
| Entry without a name | It no longer exists in the source either. Change the records there that refer to it and export the garden again |

**Generating missing care plans.** Kamerplanter generates the shared care plan of a species only when somebody opens it. It can therefore be missing in the target although the species exists. A platform admin then generates it right from the message, even if their own garden already has its own copy. Existing plans stay as they are, and a second click does no harm. One click generates at most 20 plans. The import does not start by itself afterwards.

The offer is missing when the species does not exist here yet, when it has no phases, or when two shared species have the same name (as shipped, this is the case for the German name “Dahlie”). If the species is missing, only an [update](#missing-entry) helps. If it exists, open its plan in a garden without an own copy. The generated plan is built from the activities of this installation. If an activity of the source is missing here, create it **before** you generate the plan: nobody adds steps to a shared plan that exists.

If the result says “already there”, somebody else may be generating the plan right now. Wait a moment before you upload the archive. If the message does not name every entry, more may appear at the next attempt.

##### What concerns the past { #past }

Completed tasks, finished workflows, watering and tank entries can no longer be changed in the source. If their shared template or nutrient plan is missing here, the import therefore does not refuse the garden. It takes the record over in full and leaves only the link empty.

| Record | Link that may stay empty | When |
|--------|--------------------------|------|
| Task | task template | completed or failed; also if it recurs or its workflow is still running |
| Workflow | workflow template | none of its tasks is open, started or dormant any more |
| Watering, watering log, tank fill | nutrient plan | always |

The import still refuses everything else: open, started, dormant and skipped tasks, running workflows, assignments to plants and runs, defaults of your own species and your own templates. If such a record needs the same entry, the refusal counts only that record, not the past. A name taken more than once still refuses too: you can settle it, and the link is kept.

The preview names each of these entries before the start, with the number of records (`emptied_catalogue_entries`, `emptied_catalogue_entries_total`, `emptied_records`). After the import it states what was actually left empty; the report includes the links in `nulled_references`.

!!! warning "An empty link cannot be restored"
    If you want to keep it, do not start yet. Update this installation first if the source is newer. If only the generated care plan of a shared species is missing, open it here once in a garden without its own copy. Then upload the archive again.

**At the start** the backend checks your confirmation, the mapping, the plan and the number of members before it triggers the run. A refusal creates nothing and does not change the import: it keeps waiting for its start, and you start it again after the correction, without uploading the archive again.

| Answer at the start | Meaning | What you do |
|---|---|---|
| `401 IMPORT_CONFIRMATION_REQUIRED` | your own confirmation of this archive is missing or older than one hour | confirm the archive (step 3), then start again; the import page opens the confirmation itself |
| `403` | you are no platform admin, or the request comes with an API key | start signed in as a platform admin |
| `409 IMPORT_NOT_STARTABLE` | the import is not waiting for its start: the pre-check is still running or failed, it was already started (by another admin too), is completed, a half garden is still being deleted, or the waiting time ran out | query the state; if the import is `failed`, upload the archive again |
| `422 IMPORT_MEMBER_NOT_FOUND` | a mapping names an old id that is no member of the archive, an address without an existing, active account, an account twice or an invalid role or permission; `details` names the rows concerned (old id), the import page marks them | correct the mapping, start again |
| `422 VALIDATION_ERROR` | the chosen plan does not exist, or the body holds an unknown field | correct `plan_key` |
| `422 MEMBER_LIMIT_REACHED` | the plan admits fewer members than the new garden would have — every mapped account and the owner count (if no member gets lead with management, that is you) | map fewer members or choose a plan with more members |
| `422 PLANT_IDENTITY_LIMIT_REACHED` | the garden has more plant profiles than the plan admits | choose a plan with more plant profiles |
| `429` | more than `RATE_LIMIT_TENANT_IMPORT` import requests | try again later |
| `503 IMPORT_DISPATCH_FAILED` | the server could not hand the start to the background process (because the queue was unreachable, for example); the import waits for its start again without mapping, plan and starter, `failure_reason` names the code | start again in a few minutes; if it persists, check worker and Valkey |

**In the run** the worker reads the stored archive again, checks that it is still exactly the one uploaded, and checks it once more as in the pre-check. Then it checks that every mapped account is still active and that you are still a platform admin, and holds the archive against the plan's quotas before it creates the garden. If the run fails, no garden is created, and the import waits for its start again (see [Starting again after a failed run](#start-again)):

| `failure_reason` of the run | Meaning | What you do |
|---|---|---|
| `IMPORT_CHECKSUM_MISMATCH` | the stored archive is no longer the one uploaded and confirmed | the import has ended and the stored archive is deleted; upload the archive again |
| `IMPORT_MEMBER_NOT_FOUND` | a mapped account was deleted or deactivated since the start, or is no longer an account of a person; `failure_entries` names the old ids — if the id in the archive was that of an account deleted on this installation, it appears as `_anonymized` (also afterwards); otherwise the id from the archive | correct the mapping, start again |
| `FORBIDDEN` | whoever started is no longer an active platform admin since the start | another platform admin confirms the archive and starts |
| `MEMBER_LIMIT_REACHED` | the plan was reduced after the start and admits fewer members | map fewer members or choose another plan, start again |
| `STORAGE_QUOTA_EXCEEDED` | the archive's files are larger than the plan's storage quota (counted as in a running garden: each file once) | choose a plan with more storage, start again |
| `PHOTO_QUOTA_EXCEEDED` | a plant in the archive has more gallery photos than the plan admits per plant; `failure_entries` names it | choose a plan with more photos per plant, start again |
| `PLANT_IDENTITY_LIMIT_REACHED` | the garden has more plant profiles than the plan admits | choose a plan with more plant profiles, start again |
| `IMPORT_FAILED` | the import failed in the middle of writing; everything written is removed | start again; if it fails again, check the server log |
| `IMPORT_DISPATCH_FAILED` | see "Answer at the start" | start again |

If the import fails only while writing, it removes everything it created so far — first the records it knows of, then through the regular garden deletion everything that belongs to the new garden (a write whose outcome was unclear included), along with every file under its storage path. If that removal does not fully succeed (the database is unreachable for a moment, for example), it reports `cleanup_pending`: the half garden stays in the state **importing** and so unreachable, `target_tenant_key` names it, and the next hourly retention job deletes it through the regular garden deletion; the import then waits for its start again. If a run dies (a worker restart, for example), the hourly retention job deletes the half garden through the regular garden deletion after six hours without progress and reports `failed` with `IMPORT_ABANDONED`. No half garden is left behind; only the log entries of the memberships it created stay as proof.

### Starting again after a failed run { #start-again }

After a failed run the import is back at `awaiting_start`, `failure_reason` and `failure_entries` name the fault of the last run, and the status card shows _The last start failed — no garden was created_. The uploaded archive, the preview and the confirmations stay; the server discards the mapping of the failed start, but the import page keeps your entries in the form. Adjust mapping or plan and start again — without a new upload. If your confirmation is older than one hour by now, confirm again first. If another platform admin starts, they are the acting admin of this run.

### How long a pre-checked import waits { #pre-check-wait }

An import that waits for its start keeps the uploaded archive and the display names of the archive's members in the installation. That is why it can be started for **24 hours from the upload** — after a failed run, too, the period keeps counting from the upload, and neither a confirmation nor a new start extends it. Past it, start and confirm refuse with `409 IMPORT_NOT_STARTABLE`, and the hourly retention job sets the import to `expired`, deletes the archive and clears member list and confirmations. The record keeps naming the fault of a last failed run in `failure_reason`. Upload the archive again if you still want to bring the garden in. If the archive cannot be deleted (the file storage is unreachable, for example), the job tries again every hour.

When an import ends `completed` or `failed`, it clears member list and confirmations at once; a pre-check that fails on the archive creates no member list at all. Origin, state, failure code and the admins involved stay for the import list. 30 days after its end the retention job deletes the record entirely — `completed`, `failed` and `expired` alike.

### The import list { #import-list }

Below the upload the import page shows every pre-check and import, newest first: the upload date, the origin (name and short name of the archived garden), the new garden, who uploaded and who started, the state — during a run with its step (_checking the archive_, _writing records_, _readings_) — and, on a fault, the code with the first entries, catalogue entries with their reason and the number of affected records. The next steps are on the status card. The list never names the archive's members, not even their number. An archive of a personal garden carries its owner's name: when that person deletes their account, the origin disappears from the entry. **Open** brings an entry into the status card. While an entry runs, the page reads the list again every five seconds.

An archive the pre-check refuses (`IMPORT_FORMAT_UNSUPPORTED`, `IMPORT_DOCUMENT_INVALID` …) is listed as `failed` with code and entries too. What is refused before it is stored — a missing platform-admin role, an archive too large, a missing confirmation — creates no record and is only in the security log; requests without a sign-in and a `413` before any sign-in leave nothing.

Through the API you read the list as a person with the platform-admin role (not with an API key, not in light mode):

```bash
curl "https://<your-instance>/api/v1/admin/platform/tenant-imports?offset=0&limit=50" \
  -H "Authorization: Bearer <access-token>"
```

!!! info "The checksums are no proof of origin"
    The checksums in `manifest.json` only reveal a damaged archive: whoever changes a file can recompute them. Whether an archive comes unchanged from your installation is told only by `verified`.

!!! warning "Restoring beside the original that still exists"
    If you import an archive into the **same** installation while the original garden still exists, the pre-check refuses own species because their scientific name is taken (`IMPORT_SPECIES_ALREADY_EXISTS`); no garden is created. For a single-garden restore the original is usually lost anyway; otherwise delete it first or import into another installation.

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
- **The number of files:** `manifest.json` holds one entry per file of the archive and may be at most 1 MiB. That is enough for an estimated few thousand files (not measured yet; the manual run below records the manifest's size). A garden with very many small files therefore cannot be exported even below 512 MiB: the export ends `not_importable`, and `failure_detail` names the limit. The same holds for the import's other reading limits (rows per file, unpacked size, compression ratio …, see [When the import refuses](#when-the-import-refuses)) — an export reports `completed` only when this installation's archive reader, record check (structure, ownership, references, catalogue entries, data model) and object check would accept the archive.

!!! warning "What the export's read-back does not cover"
    The export reads its finished archive back with the import's archive reader (sizes, number of files, checksums, rows, nesting), checks every record as the import of this installation does (structure, ownership, references, catalogue entries and the data model) and every file as the import does (belongs to an attachment, admitted file type, size per file). When a stored record no longer matches the data model — because it carries a value that no longer exists, for example — the export ends `not_importable`; `failure_entries` names the kind of record, its key and the field, never the value. Catalogue entries only an admin can settle, such as a duplicate name, are an exception: the export succeeds and names them with the reason in `catalogue_notes`; the import of that archive refuses until they are settled and you exported again. The export list warns about it. **Do not delete the garden** while the archive carries that warning. Archives finished before the update carry the same warning (`format_outdated`): no import takes them any more, export the garden again. It does **not** decode the images: on import every JPEG, PNG and WEBP is decoded strictly, rewritten without metadata and checked against the pixel limit. An export that reports `completed` can therefore still fail to import — for example on a damaged older photo (`IMPORT_FORMAT_UNSUPPORTED`, "not a readable image of its stated type"). Of the readings the export checks the checksum and the rows of `timeseries/readings.csv`, not the loading into TimescaleDB (see [Readings on import](#readings-on-import)). The check also runs against **this** installation: another target installation can refuse the archive when its data model does not accept a record (`IMPORT_DOCUMENT_INVALID`) or when catalogue entries are missing there or occur more than once.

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
