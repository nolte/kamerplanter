# API Reference

!!! note "Auto-generated"
    This page will be automatically generated from Google-style docstrings via `mkdocstrings`.

For interactive API docs with a running backend:

- **Swagger UI**: `http://localhost:8000/api/v1/docs`
- **ReDoc**: `http://localhost:8000/api/v1/redoc`

---

## Print & Export (REQ-032)

All print endpoints are located under the tenant-scoped path `/api/v1/t/{slug}/print/` and require a valid JWT token. Access rights mirror the permissions of the underlying data (REQ-024 RBAC) — anyone who may read a nutrient plan may also print it.

**Common query parameters (all endpoints):**

| Parameter | Type | Default | Values |
|-----------|------|---------|--------|
| `locale` | string | `de` | `de`, `en` |
| `format` | string | `pdf` | `pdf`, `csv` (tabular templates only) |

### Nutrient Plan PDF

Exports a complete nutrient plan as a PDF including the phase table, mixing instructions, water configuration, and CalMag / flushing notes.

```
GET /api/v1/t/{slug}/print/nutrient-plan/{plan_key}
```

**Path parameters:**

| Parameter | Description |
|-----------|-------------|
| `slug` | Tenant slug |
| `plan_key` | ArangoDB key of the NutrientPlan document |

**Response:** `application/pdf` with `Content-Disposition: attachment; filename="nutrient-plan-{plan_key}.pdf"`

**Example:**

```bash
curl -X GET \
  "https://api.example.com/api/v1/t/my-garden/print/nutrient-plan/nutrient_plans/42?locale=en" \
  -H "Authorization: Bearer <token>" \
  --output nutrient-plan.pdf
```

---

### Care Checklist PDF

Exports all due care tasks for a given date as a checklist with tick boxes, grouped by urgency (overdue, due today, coming up).

```
GET /api/v1/t/{slug}/print/care-checklist
```

**Query parameters (in addition to `locale` and `format`):**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `date` | string (ISO 8601) | Today's date | Reference date for due tasks, e.g. `2026-04-01` |

**Response:** `application/pdf` with `Content-Disposition: attachment; filename="care-checklist-{date}.pdf"`

**Example:**

```bash
curl -X GET \
  "https://api.example.com/api/v1/t/my-garden/print/care-checklist?date=2026-04-15&locale=en" \
  -H "Authorization: Bearer <token>" \
  --output care-checklist.pdf
```

---

### Plant Info Cards / Label PDF

Prints compact info cards with a QR code for one or more plant instances. The QR code contains the deep-link URL to the respective plant in the app.

```
GET /api/v1/t/{slug}/print/plant-labels
```

**Query parameters (in addition to `locale`):**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `plant_keys` | string | Yes | — | Comma-separated ArangoDB keys of the plant instances (at least 1) |
| `fields` | string | No | `name,scientific_name,planted_date` | Comma-separated fields to show on the card |
| `layout` | string | No | `grid_2x4` | `single` (A6), `grid_2x4` (8 per A4), `grid_3x3` (9 per A4) |
| `qr_size_mm` | integer | No | `25` | QR code side length in mm (min: 20, max: 60) |

**Possible values for `fields`:**

`name`, `scientific_name`, `family`, `planted_date`, `current_phase`, `location`, `cultivar`, `note`

The QR code is always included and cannot be deselected via `fields`.

**Response:** `application/pdf` with `Content-Disposition: attachment; filename="plant-labels.pdf"`

**Example — 8 cards per A4 page with plant name, scientific name and planting date:**

```bash
curl -X GET \
  "https://api.example.com/api/v1/t/my-garden/print/plant-labels\
?plant_keys=plant_instances/101,plant_instances/102,plant_instances/103\
&fields=name,scientific_name,planted_date,location\
&layout=grid_2x4\
&qr_size_mm=25\
&locale=en" \
  -H "Authorization: Bearer <token>" \
  --output labels.pdf
```

**Error codes:**

| HTTP status | Meaning |
|-------------|---------|
| `400` | Invalid parameters (e.g. unknown `layout` value, `qr_size_mm` out of range) |
| `401` | Not authenticated |
| `403` | No permission for this tenant or resource |
| `404` | Plan key or plant instance key not found |
| `422` | Required parameter missing (e.g. `plant_keys` for `/plant-labels`) |

---

### Bed history and care log (REQ-053)

Read endpoints of the bed history. All need a valid JWT and are open to every member of the tenant; a bed or entry of another tenant answers like a missing one with `404`.

```
GET    /api/v1/t/{slug}/locations/{key}/history                       # care entries + planting events
GET    /api/v1/t/{slug}/locations/{key}/rotation                      # timeline per year (family, nutrient demand, role)
GET    /api/v1/t/{slug}/locations/{key}/succession-recommendation     # next crop: the next step of the rotation
GET    /api/v1/t/{slug}/sites/{key}/rotation-matrix                   # crop rotation matrix: beds × years of a site
GET    /api/v1/t/{slug}/locations/{key}/soil-analyses                 # soil analyses as series per method
GET    /api/v1/t/{slug}/locations/{key}/companion-edges               # companion layer: judged neighbouring pairs
GET    /api/v1/t/{slug}/locations/{key}/summary                       # bed head incl. the nutrient hint
POST   /api/v1/t/{slug}/locations/{key}/history/backfill              # fill in an earlier year (grower and above)
DELETE /api/v1/t/{slug}/locations/{key}/history/backfill/{event_key}  # take a backfilled year back
GET    /api/v1/t/{slug}/care-events                                   # care log of the whole tenant
```

**`GET …/history`** returns the stored care entries of the bed and the planting events **derived** from plants and runs in one list, newest first. Every item carries `kind` (`care_event`, `plant_planted`, `plant_removed`, `run_started`, `run_completed`), `at` and `category` (`planting` or `removal` for planting events). For `care_event` the whole entry is in `care_event`. Here as in `GET /care-events`, a care entry lists the readable names of its plants in `plant_names` (`plant_name`, else `instance_id`, in the order of `plant_keys`; a deleted plant is missing), so the list needs no request per row. `summary` stays the stored text; the app words a position correction itself, with the plant's name.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `category` | – | Only this category (`422` for an unknown one) |
| `plant_key` | – | Only entries that name this plant (runs drop out) |
| `from`, `to` | – | Period, inclusive; `to` before `from` is `422`. An instant without a time zone is read as UTC |
| `performed_by` | – | Account key of a member. Role `viewer`/`grower`: only your own account (`403` otherwise); `lead` and the `management` scope: any member. The `_anonymized` marker cannot be filtered (`422`). Planting events have no performer and drop out |
| `include_corrections` | `false` | Also replaced entries and `position_corrected` |
| `offset`, `limit` | `0`, `50` | Page; `limit` at most 200 |

**`GET …/soil-analyses`** returns the measurements of the bed's `soil_analysis` care entries as **series per parameter and method** (`ec` by `ec_method`, `ph` by `ph_method`, the rest by `extraction_method`; `unknown` is its own method). A change of method is listed in `method_changes`. Values of different methods are never merged, compared or converted. Filters: `parameter`, `from`, `to`; `limit` (1 to 500, default 200) bounds the number of analyses, `truncated` says whether older ones were left out. A content class (`content_class`, A to E) appears only when a lab stated it by the CAL method; it is never computed. When a `soil_analysis` is created, the server writes the newest values (`ph`, `ec_ms_cm`, `humus_percent`, `caco3_percent`, each with its method, and `last_analysis_at`) into the soil profile in the same transaction, but only if the analysis is newer than `last_analysis_at`; values in a unit other than the profile's own (`pH`, `mS/cm` = `dS/m`, `%`) are not taken over and never converted. A conductivity needs its `ec_method` (`422` without). `liming_hint` (`status` = `likely`, `not_indicated` or `not_assessable`, plus `reason`) is the "liming likely worthwhile" hint of the current soil profile: `likely` only with `growing_medium_kind = native_soil`, a known `soil_texture`, `ph_method = cacl2` and `ph` below the stated `target_ph`; otherwise `reason` names the first missing precondition (`no_ph`, `not_native_soil`, `ph_method_not_cacl2`, `texture_unknown`, `no_target_ph`). There is no lime amount. <!-- REQ-053 GP-FR-122 -->

**`GET …/summary`** returns the head of the bed view (area, status, counters, last care). For a bed (`is_bed = true`) it carries `nutrient_hint`, otherwise `null`: `state` (`ok`, `check`, `likely_deficit` or `insufficient_data`), `confidence` (`low`, `medium`, `high`), `reasons[]` (reason codes, deciding ones first, for example `thresholds_without_source`, `feeding_overdue`, `k_class_low`, `preceding_nitrogen_fixer`, `standing_nitrogen_fixer`, `bark_mulch_n_binding`, `p_or_k_class_high`, `species_not_readable`, `check_salt_content`), `compost_and_p_withheld`, `withheld_source` and `sources[]`. The hint never contains a number or a fertiliser amount. Every threshold takes part only with a value and a source; none ships with one, so every bed answers `insufficient_data` with `thresholds_without_source`. The one rule active as shipped: when a lab result (CAL) puts P or K into class D/E, `compost_and_p_withheld` is `true` (compost then serves no nutrient supply, it stays possible as a soil improver) and `withheld_source` names the source (R-006). A `feeding` and a `soil_amendment` with manure or horn shavings count as N input, compost does not. `check_salt_content` ("check salt content") appears when the soil conductivity (`ec_ms_cm`) lies above a configured, sourced salt limit and was measured with the same `ec_method` the limit holds for (no conversion between methods, not for a mineral substrate). The code changes neither `state` nor an amount. No limit ships, so the code only appears once somebody configures a value with a source. Readable by every member. <!-- REQ-053 GP-FR-125 -->

### Soil hazards of a bed (REQ-054)

A bed carries its confirmed soil hazards in `soil_hazards[]`; they are read with the location (`GET …/locations/{key}` and `GET …/locations/{key}/summary`), there is no read endpoint of their own. `GET …/locations/{key}/summary` says in `soil_hazard_scope` which soil hazards the location takes: `all` (a bed), `juglone_only` (an area without a bed type), `container` (a vessel) or `hydroponic` (own or inherited hydroponics). <!-- REQ-054 §5.2, AP-API-012 -->

```
POST   /api/v1/t/{slug}/locations/{key}/soil-hazards                  # record a soil hazard or take it over from a loss (role grower and up)
DELETE /api/v1/t/{slug}/locations/{key}/soil-hazards/{hazard}         # remove a soil hazard (role lead only)
```

Each entry of `soil_hazards[]` carries `hazard` (`clubroot`, `cyst_nematode`, `root_knot_nematode`, `white_rot`, `pea_root_rot`, `sclerotinia`, `verticillium`, `juglone`), `confirmed_at` (date), `source` (`lab_test`, `advisory_service`, `clear_symptoms` - a category, no person) and, resolved from the knowledge table at read time, `pathogens`, `soft`, `hosts[]` and `non_hosts[]` (each `level` = `family`/`genus`/`species`, `name`, `evidence_status`). Only the key, the date and the source are stored.

**`POST …/soil-hazards`** takes either `hazard`, `confirmed_at` and `source` (by hand) or `plant_key` alone (the confirmed cause of a died plant of this bed; the server reads pathogen, day of the loss and source from the stored loss). Answer `201` with `location_key`, `changed: true` and `soil_hazards[]`; when the entry changes nothing, `200` with `changed: false`. `confirmed_at` lies between 1900-01-01 and today (`soil_hazard.confirmed_too_early` or `soil_hazard.confirmed_in_future`). A bed carries each hazard once: a later confirmation replaces the stored one, an earlier one changes nothing. `juglone` stands at every location that is no vessel (also a garden, zone or greenhouse), every other hazard only at a bed. `422` with `soil_hazard.container` (planter, tent, shelf, container group), `soil_hazard.not_a_bed` (a hazard other than `juglone` at a location without a bed type), `soil_hazard.hydroponic` (effective `irrigation_system` `hydro`, `nft`, `ebb_flow`: the own one, at `manual` that of the nearest parent location with another value; at a bed type only its own value counts), `soil_hazard.confirmed_in_future`, `soil_hazard.plant_not_in_bed` or `soil_hazard.loss_not_confirmed` (no soil-borne loss, no or no confirmed pathogen, or `juglone`, which is recorded by hand only). **`DELETE …/soil-hazards/{hazard}`** answers `204` and writes a row of the plan change log in the same transaction (`GET /sites/{key}/plan/audit`: `op` `delete`, `entity` `soil_hazard`, `key` = the location, `summary` = `"{hazard} confirmed {confirmed_at}"`, the editor as display name); `404` when the bed does not carry the hazard (no row then). A bed of another tenant answers `404` in both cases, like an absent one.

**`POST …/plant-instances/{key}/remove`** additionally answers `soil_hazard_follow_up` after a soil-borne loss: `kind = offer` with `location_key`, `hazard`, `confirmed_at` and `source` when the pathogen is confirmed and can be taken over (it is written only by `POST …/soil-hazards` with `plant_key`), or `kind = clean_system` at a hydroponic location; `null` otherwise. <!-- REQ-053 §11.3a Nr. 5 -->

**`GET …/companion-edges`** returns the companion layer of the bed: one judged line per neighbouring pair of plant places (`adjacent_to`) in which **both** places hold a species. A species counts when a plant stands there or a live planting run plans it there, the same set as `POST …/validate-planting`. `status` is `compatible`, `incompatible` or `unknown` and follows the same rule as the planting dialog: an incompatibility wins, else a compatibility with its `score`, else the relation is unknown. With several species on one place the strongest statement wins. `reason_code` (`companion.incompatible`, `companion.compatible`, `companion.unknown`) is the key for display, `reason` the stored reason of an incompatibility, `deciding` names the two deciding species. `slot_a` and `slot_b` carry `slot_key`, `species_keys` and `position` (`{x, y}` in plan coordinates in metres, `null` without geometry). The work is bounded: at most 2000 pairs (the first by place keys) and at most 8 species per place are judged (`species_truncated` is `true` when a place holds more). Of the judged pairs at most 500 are returned, `incompatible` first, then `compatible`, then `unknown`, each by place keys. `total` counts all pairs exactly, `truncated` is `true` when pairs are missing. When a bed has more than 2000 occupied pairs, the pairs beyond that window are not judged, whatever their status would be. <!-- REQ-053 GP-FR-134 -->

**`GET …/rotation`** returns for each year the families that stood in the bed (`family_key`, `family_name`, `nutrient_demand`, `plan_role`, `source` = `plant` or `backfill`). `years` defaults to `max(rotation pause of the families involved, 5)`, at most 10 (`422` above).

**`GET /sites/{key}/rotation-matrix`** puts these timelines of all beds of a site side by side: `columns` are the years, and for each bed `cells` holds, per year, the same list as `GET …/rotation` of that bed (family, `nutrient_demand`, `plan_role`, season). `years` as above (1 to 10); the default is read from the beds of the page, so send the `years` of the first answer when you page on. Beds are listed by name, at most 500, paged with `offset`/`limit` (`limit` at most 200); `total` is the number of beds read (after the cap of 500, the basis for paging), `truncated` is `true` when the site holds more than 500 beds and the rest is left out. A bed without the rotation check is listed with `rotation_applicable: false` and the reason in `not_applicable_reason`; years before `rotation_reset_at` are left out. Two future years follow the current one: there, and in the current year, the planting runs still planned at the bed stand with `source: planned` (by their window `planned_from`/`planned_until`), but never in a year in which something already stood in the same season. `GET …/rotation` shows no plans. Readable by every member; the budget is `RATE_LIMIT_PLAN_EXPORT` per account. <!-- REQ-053 GP-FR-135 -->

**`POST …/locations/{key}/validate-planting` when replanting.** The call optionally takes `replant_of_plant_key`, the key of the plant being replaced. That plant then no longer counts as "family stood here this year", and a residual finding depends on its cause of loss: `rotation.replant_after_biotic_failure` (warning) for disease or pests, `rotation.replant_cause_unknown` (info) for an unknown or missing cause, nothing for frost, heat, drought, waterlogging, neglect or mechanical damage. Items in `rotation[]` carry `termination_cause`. A key that is unknown, belongs to another bed or tenant, or to a plant that did not die this year is ignored without an error; after a recorded soil change (`rotation_reset_at`) the finding is dropped. <!-- REQ-053 §11.3, GP-FR-131 -->

**Cultivation window and cause class when replanting** (#2888 F-21). If the call lies within the cultivation window of the replaced plant (`planted_on` plus the `days_to_maturity` of its cultivar), it counts as a previous crop in no year; without a cultivar with a culture duration the calendar year of its loss applies, and a plant that stood longer than its window leaves out only the year of the loss. If the loss carries a cause class, the residual finding follows it: `rotation.replant_foliar_disease` (info) for `disease_foliar`, `rotation.replant_soil_borne` (warning) for `pest_soil`/`disease_soil` without a confirmed pathogen on the bed and without a substrate renewed after the loss, `rotation.replant_cause_unknown` (info) for `unknown`, nothing for `abiotic`, `mechanical`, `pest_foliar`; the finding carries `failure_cause_class`. <!-- REQ-053 §11.3a Nr. 3–4 -->

**Soil hazards in `validate-planting`** (#2888 F-21). For each soil hazard of the bed and of its parent locations in the same site (up to the first vessel) whose host the species is (finest level: species before genus before family, non-hosts excluded), `rotation[]` holds a finding: `soil_hazard.pause` (warning, `hazard_until` = end of the 3/3-evidenced cultivation pause), `soil_hazard.no_evidenced_pause` (warning without a time statement), `soil_hazard.residual` (info, `hazard_until` = end of the evidenced survival or `null`), `soil_hazard.soft` (info, soft hazard) and `soil_hazard.uncertain_host` (info, host below 3/3). Fields: `hazard`, `hazard_confirmed_at`, `hazard_stage` (`pause`, `no_evidenced_pause`, `residual`), `hazard_until`, `host_level`, `host_name`, for an inherited hazard `hazard_location_key` and `hazard_location_name` (else `null`). A bed with its own `manual` under hydroponics checks its own and the inherited hazards (REQ-053 v1.63); `substrate_replaced_on` never lifts `juglone`. The findings also come with `rotation_applicable: false` and then raise `severity`; there are none for `planter`, `tent`, `shelf`, `container` and locations with an own hydroponic value; a bed that only inherits hydroponics reports its own and the inherited hazards. A soil hazard confirmed before `soil_profile.substrate_replaced_on` reports nothing. You set `substrate_replaced_on` with `PATCH …/locations/{key}` in `soil_profile` (a day after today is a `422`). <!-- REQ-053 §11.3a Nr. 6–7, GP-FR-193 -->

**`GET …/succession-recommendation`** suggests families and species for the next year, **the order only, never an amount**. The step after the latest recorded year follows the cycle heavy feeder → medium feeder → light feeder → green manure or fallow → heavy feeder (`target`); candidates are the successors stored in the crop rotation data for that year's families (`families[]` with species, at most 20), minus the families whose rotation pause in this bed is not over (`held_back[]`). A species appears only when its nutrient demand is stored; there is no default. `status` explains an empty list: `no_history`, `demand_unknown`, `no_successor_data`, `no_matching_species` or `not_applicable` (rotation check off, reason in `not_applicable_reason`). `previous` names the year the recommendation is based on. Readable by every member. <!-- REQ-053 GP-FR-133 -->

**`POST …/history/backfill`** takes `{year, season?, species_key?, family_key?, plan_role}`. `year` lies between the current year minus 10 and minus 1 (`422 backfill.year_out_of_range`). A species names its family; a differing `family_key` is `422 backfill.family_mismatch`. Only a fallow year (`plan_role: fallow`) needs no family. The server writes the care entry itself; a client cannot set the `trigger`.

**`GET /care-events`** is the care log of the whole tenant with the same filters plus `location_key` and `include_superseded`. Without a period, bed or plant filter it shows the last 90 days.

**`GET /care-events?format=csv`** returns the same entries (same filters, same role rules) as a file instead of one page of JSON: UTF-8 with BOM, RFC 4180 quoting, a display name instead of an account key. Cells that start with `=`, `+`, `-`, `@`, a tab or a carriage return get a leading `'` so a spreadsheet does not run them as a formula. `delimiter=semicolon` is the Excel variant for locales with a decimal comma. `offset` and `limit` do not apply; more than 50,000 rows is `422 export.too_many_rows` (narrow it by bed, plant, category or period). The budget is `RATE_LIMIT_CARE_EVENTS_EXPORT` per account; the JSON list does not count against it. <!-- REQ-053 GP-FR-104 -->

**`GET /api/v1/t/{slug}/locations?site_key=…&format=csv`** returns the bed list of a site as a file instead of JSON (beds only, sorted by name; `is_bed=false` is `422 export.beds_only`; UTF-8 with BOM, cells that start with a formula character are neutralised as for the care log). As in the care-log CSV, the header row holds the column ids (`name`, `area_m2`, `assigned_to` …) and enum cells hold the API's values (`active`, `loam`, `full_sun` …); only type and irrigation zone appear with their names. `columns` is a comma-separated selection (default: `name,type,area_m2,status,soil_texture,irrigation_zone,active_plants`; the site conditions are selectable on top); an unknown name is `422 export.unknown_column`, an empty selection `422 export.no_columns`. `include_assignment=true` (default `false`) appends the column `assigned_to` with the display names of the assigned members. `delimiter=semicolon` is the Excel variant (semicolon, decimal comma), `locale=de|en` sets the language of the type names. More than 2,000 beds is `422 export.too_many_rows`. The budgets of the garden-plan exports apply, `RATE_LIMIT_PLAN_EXPORT` per account and `RATE_LIMIT_PLAN_EXPORT_TENANT` per tenant, both to `format=csv` only; the JSON list does not count against them. <!-- REQ-053 GP-FR-145, GP-FR-175 -->

---

### Bed photos (REQ-053)

Photos of a bed with a cover photo. A photo is a file of category `location` that you upload beforehand with `POST /api/v1/t/{slug}/attachments` (`category=location`); EXIF and GPS data are removed on upload. A bed or photo of another tenant answers like an absent one with `404`.

```
GET    /api/v1/t/{slug}/locations/{key}/photos                   # the bed's photos, newest first (every member)
POST   /api/v1/t/{slug}/locations/{key}/photos                   # link a photo (role grower and up)
PUT    /api/v1/t/{slug}/locations/{key}/photos/cover             # choose the cover, or clear it with null (grower and up)
DELETE /api/v1/t/{slug}/locations/{key}/photos/{attachment_id}   # remove a photo (own from grower, another member's lead only)
```

All four answer with `{location_key, cover_photo_ref, photos[], max_photos}`. An entry in `photos` carries `attachment_id`, `uri`, `thumbnail_uris`, `mime_type`, `byte_size`, `caption`, `taken_on`, `created_at`, `is_cover` and `can_remove` (whether you may remove this photo). A bed holds at most 50 photos (`max_photos`).

| Error | Meaning |
|-------|---------|
| `422 reference.not_found` | `attachment_id` is not a bed photo of your garden (another tenant, another category or absent) |
| `422 location.photo_limit_reached` | The bed already has 50 photos |
| `422 location.cover_not_a_photo` | The cover is not one of this bed's photos |
| `403` | Role too low, or another member's photo without the `lead` role |

The first photo becomes the cover automatically; if you remove the cover, the newest remaining photo becomes the cover (none is set after the last photo). `GET /locations/{key}` and the bed list name the cover in `cover_photo_ref`. A removed photo is deleted unless another bed, a gallery or a task still shows it. When you delete a bed or a site, its photos go the same way. Photos are never part of the garden plan's JSON backup; the import refuses a file whose beds contain `photo_refs` or `cover_photo_ref` with `422 import.unknown_keys`. <!-- REQ-053 GP-FR-051 -->

---

### Accept or dismiss suggested tasks (REQ-053)

A suggested task is an open task with `suggested = true`; `suggestion_reason` gives the reason. Both endpoints need the role `grower` or higher (`viewer` → `403`), write nothing but the task itself and answer with the changed task (`TaskResponse`).

```
POST /api/v1/t/{slug}/tasks/{key}/accept-suggestion    # becomes an ordinary open task
POST /api/v1/t/{slug}/tasks/{key}/dismiss-suggestion   # closes the suggestion as skipped
```

**`accept-suggestion`** sets `suggested = false` and clears `suggestion_reason`; status, due date and everything else stay. Who made the suggestion stays in `origin` and `source`.

**`dismiss-suggestion`** takes the optional body `{"reason": "…"}` (at most 500 characters, other fields → `422`) and sets `status = skipped`, `completed_at` to the moment it was closed and `completion_notes` to the reason. `suggested` stays `true`: the suggestion was never accepted, and every view that hides suggestions keeps hiding it. No care entry and no notification are written, and the task does not count as done. `POST …/tasks/{key}/reopen` brings a dismissed suggestion back.

The check and the write are one statement: if two people decide at the same time, one wins and the other gets `409`.

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `403` | `FORBIDDEN` | Role `viewer` |
| `404` | `ENTITY_NOT_FOUND` | Task not found (or not in this tenant) |
| `409` | `task.not_a_suggestion` | The task is not (or no longer) a suggestion, for example because it was already accepted |
| `409` | `task.suggestion_closed` | Dismiss only: the suggestion is already closed (completed, skipped or dismissed) |
| `409` | `WRITE_CONFLICT` | A concurrent write on the same task; try again |

### Buffered writes: `client_event_id`

A client that queues writes while offline sends each one with its own `client_event_id` (a UUID) so a retry never creates a second object. Five routes take it: `POST /care-events` and `POST /tasks/{key}/complete` in the body, `POST /tasks/batch/status` once for the whole batch (each task gets its own id derived from it), and the photo uploads `POST /attachments` and `POST /plant-instances/{key}/photos` as a form field. The id is unique per tenant.

Confirming the watering of a whole run takes it in the body as well: `POST /watering-events/confirm`, `POST /watering-events/quick-confirm` and their counterparts under `/watering-logs`. There a repeat answers `201` with the same content as the first request. Run, date or task, channel, amounts, measurements, fertilizers and route belong to the request: if one of them differs, the answer is `409 client_event.payload_mismatch` and nothing is stored. `confirm` without further values and `quick-confirm` are the same request. The id holds as long as the watering is stored; after a watering log was deleted, for another 395 days (`404 client_event.deleted`).

The first request answers as before (`201` for a new care entry). Sending the same id again answers `200` with the object the first request created and writes nothing; a completed task stays completed even if it was reopened in between. Two requests with the same id at the same moment create exactly one object. A care entry shows its `client_event_id` only to the member who wrote it. If you deleted what a request created (a photo, a task), a later retry with the same id creates nothing and answers `404 client_event.deleted`; drop the queued entry.

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `409` | `client_event.payload_mismatch` | The id was already used for a different request (another task, plant, file, category, watering or member) |
| `409` | `task.already_closed` | The task is already completed or skipped (before: `422 VALIDATION_ERROR`) |
| `404` | `task.missing` | The task was deleted or is not in this tenant (before: `404 ENTITY_NOT_FOUND`) |
| `404` | `client_event.deleted` | What this id created was deleted since; nothing was written |

In a batch, a task that is already closed is listed under `failed` with its `code`, as is a task this batch completed that was deleted since (`client_event.deleted`, never a `404` for the whole batch); a replayed task is listed under `succeeded`.

!!! warning "Not implemented yet: generating suggestions"
    Kamerplanter itself does not create tasks with `suggested = true` yet. The endpoints are ready, but in a running installation they only have something to decide once a later version creates suggestions. <!-- REQ-053 GP-FR-086, GP-API-040 -->

---

### Create a mixed culture in one step (REQ-053)

`POST /api/v1/t/{slug}/planting-runs/mixed-culture` creates one run per species of a mixed culture on the same bed, all in one step (role `grower` or higher). Each item of `runs[]` carries in `entry.row_assignment` the rows (counted from 0) its species takes. Every row belongs to exactly one species: when the rows of two items overlap, the API answers `422` before anything is stored. Only items with a row layout (`grid`, `rows`, `triangular`) and a `row_assignment` take part; an area (`zone`), free positions (`free`) and items without a layout take no rows. The error names the pairs in `details[0].conflicts` as `{"runs": [i, j], "rows": [...], "rows_total": n}` (positions in `runs[]`, the shared rows in ascending order and their count), at most 20 pairs with at most 50 rows each; `details[0].pairs_total` gives the number of all pairs, and `details[0].truncated` is `true` when anything was cut. `details[0].field` points at the later item of the first pair.

!!! note "Limit of the check"
    The row index refers to the row grid of its own item (`row_spacing_cm`, `row_direction`, edge margins). When two items use different grids, their plants can stand at the same spot although the index sets are disjoint. The planting dialog lays all species out on one shared grid; when you call the API directly, send the same row settings for every item.

**Error codes:**

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `403` | `FORBIDDEN` | Role `viewer` |
| `404` | `ENTITY_NOT_FOUND` | Bed not found (or not in this tenant) |
| `422` | `layout.row_assignment_overlap` | Two items with a row layout claim the same row index (assuming the same grid, see above) |
| `422` | `layout.spacing_required`, `layout.too_many_positions`, `plan.quota_exceeded` | The layout of one species cannot be computed or exceeds a limit |
| `422` | `VALIDATION_ERROR` with `reference.not_found` | A species or cultivar does not exist or belongs to another tenant |

---

### Switch the crop rotation check per bed (REQ-053)

`PATCH /api/v1/t/{slug}/locations/{key}` (role `grower` or higher) takes two fields for the crop rotation check that `POST …/locations/{key}/validate-planting` and `GET …/locations/{key}/rotation` evaluate:

| Field | Values | Meaning |
|-------|--------|---------|
| `rotation_enabled` | `true`, `false`, `null` | `true` switches the check on for this bed, also for pots (`planter`), tents (`tent`) and shelves (`shelf`), where it is otherwise off. `false` switches it off. `null` (default) follows the location type |
| `rotation_exempt` | `true`, `false` | Permanent crop (asparagus, berry shrubs): the check is off whatever `rotation_enabled` says. `null` is not allowed |

When the check is off, both routes answer `rotation_applicable: false` with the reason in `not_applicable_reason`: `rotation.not_applicable.rotation_exempt`, `rotation.not_applicable.disabled` (switched off for the bed) or `rotation.not_applicable.container` (pot, tent, shelf without a switch). Both fields are also part of the garden plan's JSON backup; an older file without them gives a bed that is not exempt and follows its location type. In the file both must be JSON booleans (`"yes"` or `1` gives `validation.invalid`), and the import refuses a bed with both set to `true` with `import.rotation_exempt_and_enabled`.

The switch also governs the check per plant place: when the check is off for a bed, `POST …/plant-instances` with a `slot_key` and `POST …/planting-runs/{key}/create-plants` no longer refuse a planting in that bed with `ROTATION_VIOLATION`, and `POST …/plant-instances/slots/{slot_key}/validate-planting` reports it as valid.

**One planting position, one plant.** `POST …/plant-instances` with the `slot_key` of a slot with the role `position` refuses a second plant with **409**: `slot.occupied` when a plant of the tenant stands there already (`removed_on` empty), and `slot.already_planned` with `conflicting_run_key`, `overlap_from` and `overlap_until` when a planned or running planting run reserves the spot for a window that has not ended. Both are in `details[0]` with `field: "slot_key"`. Rows and areas (`row`, `zone`) keep taking several plants. The check reads before it writes; two simultaneous requests for the same spot can both pass it, as when the plants of a planting run are created. <!-- REQ-053 V-25, GP-UX-071 -->

**Error codes:**

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `403` | `FORBIDDEN` | Role `viewer` |
| `404` | `ENTITY_NOT_FOUND` | Bed not found (or not in this tenant) |
| `422` | `patch.rotation_exempt_and_enabled` | After the change both `rotation_exempt` and `rotation_enabled` would be `true`; to exempt a switched-on bed, send `rotation_enabled: null` with it |
| `422` | `VALIDATION_ERROR` | `rotation_exempt: null` or a value that is not a boolean |

---

### Sun and reach thresholds of a site (REQ-053)

`POST /api/v1/t/{slug}/sites` and `PUT /api/v1/t/{slug}/sites/{key}` take two optional objects that set where the sun classes begin and how wide a bed may be before the hint "hard to reach" (`bed.reach_too_wide`) appears. `GET` always returns the effective values: the stored ones, else the defaults. Left out or `null` means "keep the stored value" on an edit.

| Field | Default | Meaning |
|-------|---------|---------|
| `sun_class_thresholds.full_sun_min_hours` | `6` | Full sun above this many hours of direct sun on the reference day |
| `sun_class_thresholds.partial_shade_min_hours` | `3` | Lower bound of partial shade |
| `sun_class_thresholds.shade_min_hours` | `2` | Lower bound of shade; below it deep shade |
| `sun_class_thresholds.reference_month`, `reference_day` | `6`, `21` | Reference day (21 June) |
| `reach_thresholds.both_sides_m` | `1.2` | Widest bed with access from two opposite sides |
| `reach_thresholds.one_side_m` | `0.6` | Widest bed with access from one side or unknown access |

The hour bounds must be above 0 and strictly descending, and `one_side_m` may not exceed `both_sides_m`; otherwise `422`. Kamerplanter computes nothing from the sun bounds yet; they set the help texts of the sun tiles. The hint reads a bed's access only from its access sides (`site_conditions.access_sides`), not from adjacent paths. <!-- REQ-053 GP-FR-164, GP-FR-166 -->

---

### Reading the Garden Plan: Areas (REQ-053)

`GET /api/v1/t/{slug}/sites/{key}/plan` returns the whole plan of a site. Two fields tell which locations are **areas** (a garden, terrace, balcony, greenhouse or room) and which are beds:

| Field | Meaning |
|-------|---------|
| `area_type_keys` | Every location type the plan draws as an area, sorted, also those no location of this plan has yet. A type is an area type when it is neither a bed (`is_bed`) nor carries a planting grid (`supports_layout`); tent and shelf therefore do not count. |
| `locations[].is_area` | `true` for an area. For every other location the field is absent. For an area, `bed_status` has no meaning. |
| `bed_type_keys` | Every location type flagged `is_bed`, sorted. A client checks the rule "two beds of one parent location do not overlap" (`bed.overlap`) with it before the save; the server still checks it. |
| `locations[].parcel_label` | The bed's fixed parcel number (one line, at most 40 characters). Absent when none is set. |

A bed lying completely inside an area names it in `parent_location_key` only when it was created inside the area after the area; there is no endpoint to move existing beds into an area. Both fields are additions; older clients read the response unchanged. <!-- REQ-053 §9.5, GP-UX-071, #2913 -->

**Writing the parcel number.** You set `parcel_label` with `PATCH /api/v1/t/{slug}/locations/{key}` or with `update_fields` in the plan batch; `null` or a blank text removes it, surrounding space is stripped. More than 40 characters, a line break, a control or bidi character give `422`. `PUT /locations/{key}` leaves the value unchanged. The bed list CSV has the selectable column `parcel_label`, and the JSON backup carries the field. <!-- REQ-053 GP-FR-176 -->

**Caching.** `GET …/sites`, `GET …/sites/{key}/plan` and `GET …/locations/{key}/summary` answer with `Cache-Control: private, no-cache`: the browser may keep them for the offline view but must ask the server before every reuse. Every other answer under `/api/v1/` carries `Cache-Control: no-store`, an error answer of these three included. The app fetches the three paths with the request cache mode `no-store`, so only its own offline store, separated per account and garden, keeps them and not the general browser cache; `POST /auth/logout` and `/auth/logout-all` also answer with `Clear-Site-Data: "cache"`. Your own clients should fetch the three paths the same way. <!-- REQ-053 §32.6 Pkt. 13 -->

---

### Garden Plan (PDF, SVG, JSON backup)

Three exports of one site's garden plan (REQ-053). All three need a valid JWT and are open to every member of the tenant. A site of another tenant answers `404`, like an absent one. Each route allows `RATE_LIMIT_PLAN_EXPORT` requests per account (default 10 a minute) and `RATE_LIMIT_PLAN_EXPORT_TENANT` per tenant (default 30 a minute); above that the API answers `429` with `Retry-After`.

```
GET /api/v1/t/{slug}/print/garden-plan/{site_key}        # PDF
GET /api/v1/t/{slug}/sites/{key}/plan/render.svg         # SVG download
GET /api/v1/t/{slug}/sites/{key}/plan/export             # JSON backup
```

**Partial export of the JSON backup** (GP-FR-172): `scope` is `site` (default), `selection` (exactly the beds named in `keys`; a garden object as `object:<key>`) or `subtree` (the named beds with everything below them). `keys` is a comma-separated list of at most 100, not allowed with `site`. A partial file has no plan settings, holds only the zones of its beds, and references that leave the file are `null`. A key the site does not hold is `404`; `422` for missing, too many or invalid keys (`export.keys_required`, `export.too_many_keys`, `export.keys_not_allowed`, `export.object_key_in_subtree`).

**Query parameters of the PDF and the SVG:**

| Parameter | Default | Description |
|-----------|---------|-------------|
| `scale` | `auto` | `auto` or one of `1:20`, `1:25`, `1:50`, `1:75`, `1:100`, `1:125`, `1:150`, `1:200`, `1:250`, `1:300`, `1:400`, `1:500`. `auto` takes the finest scale at which the plan fits the page |
| `paper` | `a4` | `a4` or `a3` |
| `orientation` | `landscape` | `landscape` or `portrait` |
| `layers` | `beds,objects,plants,labels` | Comma-separated: `grid`, `beds`, `objects`, `slots`, `plants`, `labels`. Boundary, scale bar, north arrow and legend are always drawn |
| `locale` | `de` | `de` or `en` |
| `color` | `#2e7d32` | Accent colour of the garden boundary, `#rrggbb` (send the `#` as `%23`) |
| `bed_list` | `false` | PDF only: add a second page with the bed list (name, area, status, sun) |

The response carries `X-Plan-Scale` (for example `1:50`). `X-Plan-Suggested-Paper: a3` appears when A4 would need a scale coarser than 1:200.

The PDF contains no member names, assignments, notes or coordinates. The SVG uses millimetres in its `viewBox` (1 m = 1,000 units) and is delivered as an attachment with `X-Content-Type-Options: nosniff` and `Content-Security-Policy: default-src 'none'` (the SVG carries no `style` element or attribute). The JSON backup carries `schema_version: "1"` with the plan settings, locations, slots and garden objects, but no plants, tasks, events or account references.

**Error codes:**

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `404` | `ENTITY_NOT_FOUND` | Site not found (or not in this tenant) |
| `422` | `plan.empty` | The plan has no boundary and nothing placed on it |
| `422` | `plan.does_not_fit` | PDF only: the fixed `scale` does not fit the paper; choose a coarser scale or A3 |
| `422` | `VALIDATION_ERROR` | A query value outside the lists above |

---

### Garden Plan import (JSON backup)

Restores a plan from the JSON backup above (REQ-053). **Only a lead** may import; a grower or viewer gets `403` before the file is read. A site of another tenant answers `404`. The route allows `RATE_LIMIT_PLAN_IMPORT` requests per tenant (default 3 a minute) and a body of up to 5 MB.

```
POST /api/v1/t/{slug}/sites/{key}/plan/import
```

```json
{
  "mode": "replace",
  "dry_run": true,
  "force": false,
  "confirm_site_name": null,
  "document": { "schema_version": "1", "...": "the file from GET …/plan/export" }
}
```

| Field | Description |
|-------|-------------|
| `mode` | `replace` swaps the site's locations and garden objects for the file's and writes the state it overwrites to the change log first (a snapshot); `merge` only adds |
| `dry_run` | `true` checks the file and answers the report; nothing is written |
| `force` | Lifts only the condition that no bed holds an active plant. Those beds, and the locations above them, then stay |
| `confirm_site_name` | `replace` (not a dry run) needs the exact name of the site |
| `target` | `same_site` (default), `other_site` or `other_tenant`: where the file goes. Keys are always new. For the last two, a reference that is not in the file is never resolved against the site (`null` and `dropped_references[]` with reason `outside_file`/`not_found`). `other_tenant` needs the lead role in the target account; nothing is read from another account |
| `offset_m` | `merge` only: `[dx, dy]` in metres (finite, at most ±1000), added to every shape of the file; `replace` answers `422` `import.offset_requires_merge`, an invalid value `422` |
| `document` | The backup file |

The answer is the same report for a dry run and an applied import: `would_create`, `would_update` and `would_delete` (counts of `locations`, `garden_objects`, `slots`, `plan_settings`; `would_delete.bed_photos` names the photos of the deleted beds, which are deleted after the import unless something else still names them), `kept_locations`, `dropped_references[]` (`entity`, `key`, `field`, `reason`), `errors[]` (`field`, `code`, `key`), `applied`, `plan_revision`, `snapshot_written`. A dry run lists geometry and limit violations in `errors[]` with status `200`; an applied import with errors answers `422`.

Keys of the file are never kept: every location, garden object and slot gets a new key. A reference that leaves the file is resolved against the target site only, otherwise it is set to empty and reported in `dropped_references[]`. Links to Home Assistant entities and actuators are never imported.

The frost exposure of a bed (`frost_exposed` in `locations[]`) is part of the file and is taken over as it stands there; `null` means "inherit from the site type". If the field is missing (a file from an older version), the import derives it from `site_conditions.microclimate.frost_risk`: `high` becomes `true`, `low` becomes `false`, everything else inherits.

The rain override of a bed (`rain_exposed` in `locations[]`) is also in the file: `true` or `false` is taken over, `null` means "site type default". If the field is missing (a file from an older version), the bed follows its site type after the import. The site's default storage capacity is not part of the backup.

**Error codes:**

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `403` | `import.forbidden` | Not a lead |
| `404` | `ENTITY_NOT_FOUND` | Site not found (or not in this tenant) |
| `409` | `import.not_empty` | `replace` while a bed holds an active plant; remove the plants or send `force` |
| `409` | `plan.revision_conflict` | Someone saved the plan while the import ran |
| `413` | `REQUEST_BODY_TOO_LARGE` | More than 5 MB |
| `422` | `import.schema_version_missing`, `import.schema_version_unsupported` | The file is no backup of a version this installation reads |
| `422` | `import.schema_migration_failed` | An older backup could not be converted to the current version |
| `422` | `import.unknown_keys` | The file holds top-level parts this version does not know (a newer file) |
| `422` | `import.site_name_mismatch` | `replace` without the exact site name |
| `422` | `import.offset_invalid`, `import.offset_requires_merge` | `offset_m` is not finite or beyond ±1000 m / belongs to `merge` only |
| `422` | `plan.quota_exceeded`, `import.too_deep`, `import.parent_cycle`, `import.duplicate_key`, `import.duplicate_slot_id`, `geometry.invalid`, `geometry.outside_parent`, `bed.overlap`, `slot.outside_bed` | The file breaks a limit or a geometry rule |
| `422` | `import.rotation_exempt_and_enabled` | A bed of the file is a permanent crop (`rotation_exempt: true`) and has `rotation_enabled: true` as well; `details[].field` names `locations[i].rotation_enabled` |
| `429` | | Import budget of the tenant used up; `Retry-After` names the wait |

---

### Frost dates of a site (REQ-015-A)

`POST /api/v1/t/{slug}/sites` and `PUT /api/v1/t/{slug}/sites/{key}` take `last_frost_date_avg`, `first_frost_date_avg` and `eisheilige_date` as dates. Only day and month count, the year is arbitrary. On update:

- Key left out: the stored date stays.
- Date: the date is stored, with the origin `manual` if day or month changed.
- `null`: the date is cleared. Last and first frost fall back to the reference value of the hardiness zone (origin `zone`), if there is one and the site is of type `outdoor`, `greenhouse` or `balcony` and not on the southern hemisphere. Until now `null` kept the stored date.

The response names the origin in `last_frost_date_source` and `first_frost_date_source`: `manual`, `zone` or `null` (no date, or unknown origin). In the body it is ignored.

`GET /api/v1/t/{slug}/calendar/sowing` additionally returns `last_frost_source` (`manual`, `zone`, `unknown`, `default` = assumed), `eisheilige_assumed` and `protected_site` in `frost_config`. An entry with `notes: ["sowing_months_before_frost_end"]` has no planting-out bar because its direct-sow months end before the frost-safe day.

### Choosing or clearing the hardiness zone (REQ-039) {#choosing-or-clearing-the-hardiness-zone}

`POST /api/v1/t/{slug}/sites` and `PUT /api/v1/t/{slug}/sites/{key}` take the zone in `hardiness_zone` or in `climate_zone`. On create, a zone in either field counts as chosen: both fields carry it, with the origin `manual`. On update:

| Body | Effect |
|------|--------|
| `hardiness_zone` with another zone than stored | This zone, origin `manual` |
| `hardiness_zone` as stored | Counts as unchanged: zone and origin stay, unless `climate_zone` names a new zone. An empty `climate_zone` beside it is ignored |
| `climate_zone` with another zone (`1a`–`13b`) than stored | This zone, origin `manual` |
| `climate_zone: ""`, not empty before | No zone any more |
| `climate_zone: ""` and `hardiness_zone: null` | No zone any more, even if `climate_zone` was empty already |
| Both left out or as stored | Zone and origin stay. A zone that only `climate_zone` holds so far is taken over as `hardiness_zone` with the origin `manual` |
| Keep a derived zone as `manual` with the same value | Two calls: first `climate_zone: ""` with `hardiness_zone: null`, then `hardiness_zone` with the zone |
| `climate_zone` with other text | The text is stored and never becomes `hardiness_zone`; the stored zone stays |

`hardiness_zone` takes only `1a` to `13b`; anything else is answered with `422`. This also applies if another value is stored from before and you send it back: leave the field out then. Case and surrounding blanks do not count in either field.

Exception: if the site has no `hardiness_zone`, the hardiness traffic light reads the text in `climate_zone` and also recognises a zone number such as `7` or `USDA 7b` in it. Frost dates do not use such text.

A chosen zone fills empty frost dates with its reference value (only `outdoor`, `greenhouse` and `balcony` on the northern hemisphere) and replaces earlier reference values; entered dates stay.

### Soil-water balance: default and rain override (REQ-037)

Two fields control the soil-water balance of the watering demand; only the `lead` role changes either. The watering demand itself has no endpoint of its own; it flows in through the care reminders and the suggested watering volume.

| Field | Resource | Values | Meaning |
|-------|----------|--------|---------|
| `soil_water_capacity_default_mm_per_dm` | Site (`PUT /api/v1/t/{slug}/sites/{key}`) | number from 1 to 30 (mm per dm of root zone) or `null` | Default usable field capacity for beds whose substrate and soil texture give no value. No preset: `null` until a lead sets it |
| `rain_exposed` | Location | `true`, `false` or `null` | `null` = the default of the site type applies (outdoor yes, greenhouse and balcony no) |

If you leave the key out of the body, the resource keeps the stored value. `null` clears it. A request without the lead role that changes, sets or clears the value answers `403`; sending the stored value back unchanged stays allowed. A value outside 1 to 30 is `422`.

### Create beds from a CSV bed list

Creates beds from a CSV file. <!-- REQ-053 GP-FR-174 --> **Only the lead** may import; growers and viewers get `403` before the file is read. A site of another tenant answers `404`, also before reading. `RATE_LIMIT_PLAN_CSV_IMPORT` requests per account (default 10 per minute) and `RATE_LIMIT_PLAN_CSV_IMPORT_TENANT` shared per tenant (default 30 per minute) apply.

```
POST /api/v1/t/{slug}/sites/{key}/beds/import-csv?dry_run=true
Content-Type: text/csv
```

The body is the file itself (raw, not multipart). The accepted content types are `text/csv`, `text/plain` and `application/vnd.ms-excel`; anything else answers `415`. The file is UTF-8 (a BOM is allowed), uses `;` as the delimiter and has at most 1 MiB, 500 rows and 100 columns. Header: `Name;Typ;Breite_m;Länge_m` (also `Laenge_m`; English `name;type;width_m;length_m`), optionally `Sonne`/`sun`, `Bodenart`/`soil_texture` and `Zone`/`irrigation_zone`. Numbers take a decimal comma or point. A leading formula character (`=`, `+`, `-`, `@`, tab, CR) of a text cell is removed and reported as a warning.

| Query parameter | Default | Description |
|-----------------|---------|-------------|
| `dry_run` | `true` | `true` checks the file and answers the report; nothing is written. `false` writes the valid lines in one transaction and skips the faulty ones |
| `expected_revision` | – | The `plan_revision` of the dry run; if the plan changed since then, the route answers `409` |

The beds are placed as rectangles in rows from the top-left corner of the garden boundary, 0.5 m apart, wrapping at the width of the boundary and stepping around existing beds. The write goes through the same path as a batch (containment, overlap, site quota, revision, change log with one `import_csv` entry).

**Response (the same for dry run and import):**

| Field | Description |
|-------|-------------|
| `dry_run` | As requested |
| `rows_total`, `rows_valid`, `rows_skipped` | Data lines of the file (empty lines are not counted), valid lines and skipped lines |
| `rows[]` | The valid lines in file order: `line`, `name`, `location_type_key`, `width_m`, `length_m`, `origin` (lower-left corner, `[x, y]`), `sun_exposure`, `soil_texture`, `irrigation_zone_key`, `location_key` (set only after the write) |
| `errors[]`, `errors_total` | Errors per line: `line` (the header is line 1), `column` (as the file spells it, `null` for the placement) and `code`. At most 500 are listed, the total stays exact. The cell value is never part of the response |
| `warnings[]`, `warnings_total` | Like `errors[]`, for warnings |
| `ignored_columns[]`, `ignored_columns_total` | Unknown header columns (cut to 64 characters, at most 50 listed) |
| `applied` | `true` once the valid lines were written; `false` for a dry run or without a valid line |
| `plan_revision` | The plan revision the check ran against, or the one the write produced |

**Whole-file error codes:**

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `403` | `import.forbidden` | Not a lead |
| `404` | `ENTITY_NOT_FOUND` | Site not found (or not in this tenant) |
| `409` | `plan.revision_conflict` | The plan changed since the dry run (`expected_revision`) |
| `413` | `REQUEST_BODY_TOO_LARGE` | More than 1 MiB |
| `415` | `UNSUPPORTED_MEDIA_TYPE` | The content type is none of the above |
| `422` | `csv.invalid_encoding`, `csv.invalid_delimiter`, `csv.empty`, `csv.malformed`, `csv.too_many_columns` | The file cannot be read: not UTF-8, no `;` delimiter, empty or without a header, not readable as CSV, more than 100 columns |
| `422` | `csv.missing_column`, `csv.duplicate_column` | A required column is missing or a column appears twice in the header |
| `422` | `plan.quota_exceeded` | More than 500 rows, or the site would exceed 500 beds and garden objects |
| `422` | `batch.too_complex` | The placement exceeded its time budget; nothing was written |
| `429` | | Budget per account or per tenant used up; `Retry-After` names the wait |

**Line error codes** (listed in `errors[]`, the line is skipped):

| Code | Meaning |
|------|---------|
| `csv.required` | A required value is missing |
| `csv.too_long` | The text is too long |
| `csv.invalid_number` | Not a valid number (thousands separators and units are not allowed) |
| `csv.out_of_range` | The value is outside the allowed range |
| `csv.unknown_type` | The type is unknown |
| `csv.not_a_bed_type` | The type exists but is not a bed type |
| `csv.unknown_value` | `Sonne` or `Bodenart` is unknown |
| `csv.unknown_zone` | No irrigation zone of that name at the site |
| `csv.ambiguous_zone` | Several irrigation zones carry the name |
| `csv.does_not_fit` | The bed finds no space inside the garden boundary |
| `geometry.outside_parent`, `bed.overlap`, `geometry.invalid` | The plan rules refuse the bed after placement (outside a non-rectangular boundary, overlapping, invalid shape) |

`csv.formula_stripped` appears as a warning in `warnings[]`: the leading formula character of a cell was removed.

---

### Garden Plan save: geometry errors

`PUT /api/v1/t/{slug}/sites/{key}/plan/boundary` (the boundary) and `POST …/plan/batch` (a batch of operations) refuse a shape that breaks a geometry rule with `422` `VALIDATION_ERROR` (REQ-053). On the boundary route, a vertex or origin outside the plan's coordinate range (0 to 1000 m) carries `code: "geometry.invalid"`; for a polygon or polyline vertex the entry also carries `point_index`, the position of the first such vertex in `points` (counted from 0). The other shape rules there (dimensions, vertex count, rotation) answer with the generic `code: "value_error"`. In a batch, every geometry defect carries `code: "geometry.invalid"` with `op_index` naming the operation and, for a vertex, `point_index`. Slots and bed templates are saved on their own endpoints in the bed's frame (−1000 to 1000 m) and report an out-of-range vertex the same way.

---

### Earlier states of the plan (snapshots)

A `replace` import writes the plan it overwrites to the change log as an `import_snapshot` (kept as long as the log, one year; a site keeps at most its 20 newest snapshots, and a `replace` or restore that writes a 21st removes the oldest). Both routes are **lead only**; a site of another tenant answers `404`, and so does a snapshot of another site or tenant.

```
GET  /api/v1/t/{slug}/sites/{key}/plan/snapshots                        # list, newest first, paged (limit/offset)
POST /api/v1/t/{slug}/sites/{key}/plan/snapshots/{audit_key}/restore    # { "dry_run": true, "force": false, "confirm_site_name": null }
```

The list names, per snapshot, `audit_key`, `revision`, `at`, `summary`, `changed_by_name` and the number of locations, garden objects, slots and zones, never the plan itself. The restore is a `replace` with the stored plan (same checks and same report as the import; `confirm_site_name` is required unless `dry_run`); the plan it overwrites is saved as a snapshot of its own first. Zones of the site that the snapshot does not name are retired. `409` `import.not_empty` while a bed holds an active plant (`force` lifts that). A `merge` import creates no snapshot.

---

### Thinning a zone: zone stand (REQ-053)

**`GET /slots/{key}/thinning`** returns the thinning plan of a sown slot. `max_count` is the most single plants one operation creates (500). For a zone, `max_stand_count` also names the most plants that may be recorded as a stand (100,000); for a row it is `null`.

**`POST /slots/{key}/thinning`** thins the slot. Up to `max_count`, single plants are created as before. If the number for a **zone** is higher, no plants are created and the answer carries `stand_quantity` with the recorded number (otherwise `null`). The stand is added to the run's `actual_quantity`, the care entry has no `plant_keys` (whole bed), and the slot keeps `sown_at` and gets `thinned_at`. A row above 500 and a zone above `max_stand_count` still answer `422` `plan.quota_exceeded`. Sowing or thinning a slot that holds a stand answers `409` `slot.occupied`; clearing the bed ends the stand.

| Response | New field | Meaning |
|----------|-----------|---------|
| Slot (`GET /slots/{key}`) and planting (`GET /locations/{key}/plantings`) | `thinned_at` | Day a zone was thinned into a stand, otherwise `null` |
| Plant state (`GET /locations/{key}/plant-states`) | `kind = "stand"`, `sown_on` | `planted_on` is the thinning day, `sown_on` the sowing day, lifecycle `active`, `plant_key` is `null` |

### Irrigation zones, watering round and zone quota (REQ-053)

Irrigation zones belong to a site. Every member may read; creating, changing and assigning beds needs "grower" or above; only the lead may delete. A zone or site of another tenant answers like a missing one with `404`.

```
GET|POST         /api/v1/t/{slug}/sites/{key}/irrigation-zones         # list, paged (limit/offset) | create
GET|PATCH|DELETE /api/v1/t/{slug}/irrigation-zones/{key}
PUT              /api/v1/t/{slug}/irrigation-zones/{key}/locations     # { "location_keys": [...] } replaces the beds
GET              /api/v1/t/{slug}/irrigation-zones/{key}/status        # last watering, next, demand, consumption, hints
POST             /api/v1/t/{slug}/irrigation-zones/{key}/log-watering  # watering round
```

**Assigning beds:** A bed belongs to at most one zone. If it already lies in another zone of the same site, `PUT …/locations` moves it without asking; the response says so in `moved_from`. A bed outside the site is `422` `reference.not_found` with its position.

**Watering round:** body `{ "volume_liters": 60, "allocation": "by_area", "performed_at": null, "summary": "Morning round" }`. `volume_liters` more than 0 and at most 100,000; `allocation` is `by_area` (by the beds' `area_m2`) or `equal`; `summary` at most 500 characters. The response (`201`) names `event_keys`, `shares` (litres per bed), `allocation`, `performed_at` and `skipped_location_keys` (with `by_area`, the beds without an area). Every bed gets one watering entry, all in one transaction, each marked with its `allocation`: the amount is divided, not measured. Each account may log `RATE_LIMIT_ZONE_LOG_WATERING` rounds (default 20 per minute). There is no `by_demand` distribution and no "rain - skipped" round.

**Zone quota:** A site holds at most 500 zones. Creating a 501st answers `422` `irrigation_zone.quota_exceeded`; so does a `merge` or `replace` import after which the site would hold more than 500 zones. A zone in the file has no stable identity: importing the same file twice with `merge` creates its zones twice. If a site holds more than 500 zones anyway, `GET /sites/{key}/plan` (with zones), the export and a `replace` import answer `422` `irrigation_zone.quota_exceeded` instead of silently cutting the list.

| HTTP status | Code | Meaning |
|-------------|------|---------|
| `403` | `FORBIDDEN` | Role too low (viewer writes, grower deletes) or technical coupling without the `technical` admin scope |
| `404` | `ENTITY_NOT_FOUND` | Zone or site not found (or not in this tenant) |
| `422` | `irrigation_zone.no_beds`, `irrigation_zone.no_bed_area` | The round has nothing to divide (no beds; with `by_area`, no bed with an area) |
| `422` | `irrigation_zone.quota_exceeded` | More than 500 zones on the site |
| `422` | `reference.not_found` | Bed, water source or actuator does not belong to the site or tenant |

---

### Bed templates and a bed from a template (REQ-053)

```
GET|POST     /api/v1/t/{slug}/bed-templates                    # system templates and your own, by name, paged
PATCH|DELETE /api/v1/t/{slug}/bed-templates/{key}
POST         /api/v1/t/{slug}/sites/{key}/plan/place-template  # { "template_key", "origin": [x, y], "rotation_deg": 0, "expected_revision" }
```

Creating and changing templates needs "grower" or above, deleting needs the lead; only platform admins change and delete system templates. A tenant owns at most 200 templates (`422` `bed_template.quota_exceeded`). Deleting removes the provenance key `template_key` from the beds placed from it.

`place-template` creates one bed through the same path as a batch `create_location` (one transaction, one revision) and answers like the batch; `key_map.template_bed` names the new bed. `origin` is where the template's anchor lands in the plan (rectangle: lower-left corner, circle: centre, polygon: first vertex); `rotation_deg` (0 to below 360) is added to the template's own rotation. Order of checks: template (`422` `reference.not_found`, a foreign one like a missing one), geometry (`422` `geometry.invalid`), placement (`422` `geometry.outside_parent`, `bed.overlap`), last the revision (`409` `plan.revision_conflict`). Recurring tasks of a template are not created.

---

### New season from the previous year (REQ-053)

```
POST /api/v1/t/{slug}/sites/{key}/plan/new-season    # { "year": 2027, "dry_run": true, "expected_revision": null }
```

**Lead only.** For each bed without an active plant the route re-creates the places of the planting runs that ended in `year − 1` as free planting positions. Beds with an active plant, retired beds and beds that would exceed 2,000 positions are skipped and named in the report. Zones, plants, runs and history stay unchanged. `dry_run` is the default and writes nothing; without it everything runs in one transaction with a change-log entry. `year` is a whole number and at most next year (`422` `season.invalid_year`); a plan changed since `expected_revision` is `409` `plan.revision_conflict`. The tenant's import budget applies (`RATE_LIMIT_PLAN_IMPORT`). The response names `year`, `source_year`, `dry_run`, `applied`, `plan_revision`, `beds_copied`, `beds_skipped`, `slots_to_create` and per bed a `status` (`copied`, `skipped_active_plants`, `skipped_retired`, `skipped_slot_quota`, `nothing_to_copy`) with the number of positions.

---

### List Available Templates

Returns a list of all registered print templates.

```
GET /api/v1/print/templates
```

This endpoint is not tenant-scoped and only requires a valid authentication token.

**Example response:**

```json
[
  {
    "type": "nutrient_plan",
    "label_de": "Nährstoffplan",
    "label_en": "Nutrient Plan",
    "formats": ["pdf"],
    "locales": ["de", "en"]
  },
  {
    "type": "care_checklist",
    "label_de": "Pflege-Checkliste",
    "label_en": "Care Checklist",
    "formats": ["pdf"],
    "locales": ["de", "en"]
  },
  {
    "type": "plant_label",
    "label_de": "Pflanzen-Infokarte",
    "label_en": "Plant Info Card",
    "formats": ["pdf"],
    "locales": ["de", "en"]
  }
]
```

---

---

## Notifications and reminder type

```
POST /api/v1/t/{slug}/notifications/{key}/act?action_id=confirm&task_key={task_key}   # perform an action of one of your notifications
```

The answer is the notification; `acted_action_id` names the action performed. Allowed are the actions in `actions`, always `dismiss` (close it without doing anything) and, for `care.*`, also `confirm`, `confirm_watering` and `done`. Any other action is a `422`, and so is a confirmation of a reminder without a known type (`care.reminder`). `action_id` has at most 64 characters. A confirmation needs the role `grower` or `lead` (otherwise `403`).

For a care reminder, `data.task_key` names the task it belongs to. Send that value as `task_key`: after a confirmation the notification stays read and still names the finished task. When the next watering is due, it announces that one and is unread again. Only `task_key` tells a late repetition apart from it then. An open reminder that is not due yet cannot be confirmed here: the answer is `422` with the code `reminder_not_due`, and `details[].due_date` names the day from which it can. Record early care with `POST /api/v1/care-reminders/plants/{plant_key}/confirm`.

| Request | What holds for a repetition |
|---------|-----------------------------|
| with `task_key` | The care is recorded at most once per task, also for simultaneous requests and across two of your notifications about the same task. If the notification announces another task by now, the request changes nothing and answers `200` with the current state. |
| without `task_key` | Simultaneous requests record the care only once as well. A confirmation within 5 minutes of the last one for the same plant and type counts as a repetition. After that it confirms whatever the notification announces then, possibly the next watering. |

Not covered: if you confirm at the same moment by another route (care endpoint, completing the task), the care can be recorded twice. If the server is terminated in the middle of a confirmation, the notification can read as confirmed although the care is not recorded; the task then stays open.

A task (`TaskResponse`) of the category `care_reminder` states in `reminder_type` what it reminds of, for example `watering`; for every other task the field is `null`. Read the type from this field, not from the name: names can be changed.

---

## Browser Push / PWA Notifications

All three endpoints are located under the tenant-scoped path `/api/v1/t/{tenant_slug}/notifications/pwa/` and require a valid JWT token.

### Retrieve the VAPID Public Key

Returns the instance's VAPID public key. The browser requires this key to create a push subscription.

```
GET /api/v1/t/{tenant_slug}/notifications/pwa/vapid-public-key
```

**Response (200):**

```json
{
  "vapid_public_key": "BNm..."
}
```

If no VAPID key pair is configured, the endpoint responds with `503 Service Unavailable`.

---

### Register a Push Subscription

Registers the current device for browser push notifications. The subscription data is provided by the browser after calling `PushManager.subscribe()`.

```
POST /api/v1/t/{tenant_slug}/notifications/pwa/subscribe
```

**Request body:**

```json
{
  "endpoint": "https://fcm.googleapis.com/fcm/send/...",
  "keys": {
    "p256dh": "...",
    "auth": "..."
  }
}
```

**Response:** `201 Created` on success, `409 Conflict` if the subscription for this device is already registered.

---

### Deregister a Push Subscription

Removes the subscription for the current device. After this, no browser push notifications will be sent to that device.

```
POST /api/v1/t/{tenant_slug}/notifications/pwa/unsubscribe
```

**Request body:**

```json
{
  "endpoint": "https://fcm.googleapis.com/fcm/send/..."
}
```

**Response:** `204 No Content` on success, `404 Not Found` if the subscription was not found.

---

### See Also

- [Print Views & Export — User Guide](../user-guide/print-export.md)
- [Fertilization Logic](../user-guide/fertilization.md)
- [Care Reminders](../user-guide/care-reminders.md)
- [Environment Variables — Browser Push (VAPID)](environment-variables.md#browser-push-pwa-vapid)

---

## Site Weather Forecast & Frost Early-Warning <!-- REQ-046 / Issue #392 -->

Both endpoints live under the tenant-specific path `/api/v1/t/{tenant_slug}/` and require a valid JWT token. There is no separate role restriction — any active tenant member (including the **Viewer** role) may read. Both endpoints are **graceful**: if no weather source is configured, no GPS coordinates are stored for the site, or the weather forecast feature is disabled by the operator (`WEATHER_ENABLED=false`), they return empty/`null` forecast fields instead of an error.

### Retrieve a Site's Daily Weather Forecast

Returns the in-horizon daily forecasts for a site (from the [weather source infrastructure](../user-guide/weather-sources.md)) plus the aggregated proactive frost early-warning summary. Backs the "Weather forecast" dashboard widget.

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/weather-forecast
```

**Response (200):** `SiteWeatherForecastResponse`

```json
{
  "site_key": "sites/42",
  "forecasts": [
    {
      "forecast_date": "2026-07-07",
      "temp_min_c": -1.5,
      "temp_max_c": 6.0,
      "precipitation_mm": 0.0,
      "wind_speed_kmh": 10.0,
      "humidity_percent": 80.0,
      "weather_code": "clear",
      "source": "open-meteo",
      "data_kind": "forecast"
    }
  ],
  "forecast_frost_warning": true,
  "forecast_min_temperature": -1.5,
  "forecast_expected_date": "2026-07-07",
  "forecast_source": "open-meteo"
}
```

| Field | Type | Meaning |
|------|-----|----------|
| `forecasts` | list | Daily forecasts within the configured forecast horizon (default: today + 1 day), each with a provenance label (`source`, `data_kind`) |
| `forecast_frost_warning` | boolean \| null | `true` when at least one day in the horizon reaches a minimum temperature at or below the forecast frost threshold; `null` when no usable forecast is available |
| `forecast_min_temperature` | number \| null | Minimum temperature of the earliest expected frost day |
| `forecast_expected_date` | string \| null | Date of the earliest expected frost day |
| `forecast_source` | string \| null | Weather source that this frost day comes from |

### Additional Fields on a Location's Frost Warning (`Location`)

The existing reactive frost warning now additionally returns the proactive forecast for the site that this location belongs to. The reactive `frost_warning` field is unchanged, so the Home Assistant coordinator stays compatible.

```
GET /api/v1/t/{tenant_slug}/locations/{key}/frost-warning
```

**Response (200):** `FrostWarningResponse` — in addition to the existing fields (`location_key`, `frost_warning`, `temperature_celsius`, `threshold_celsius`, `source`, `entity_id`):

| Field | Type | Meaning |
|------|-----|----------|
| `forecast_frost_warning` | boolean \| null | Proactive forecast for the associated site (additive, see above) |
| `forecast_min_temperature` | number \| null | Expected minimum temperature of the earliest frost day |
| `forecast_expected_date` | string \| null | Date of the earliest expected frost day |
| `forecast_source` | string \| null | Provenance of the underlying forecast |

### See Also

- [Dashboard: Weather Forecast and Frost Early-Warning — User Guide](../user-guide/dashboard.md#weather-forecast-and-frost-early-warning)
- [Notifications: Frost Early-Warning — User Guide](../user-guide/notifications.md#frost-early-warning)
- [Weather Sources per Location — User Guide](../user-guide/weather-sources.md)
- [Environment Variables — Weather Forecast & Frost Early-Warning](environment-variables.md#weather-forecast-frost-early-warning)

---

## Water Balance of a Site <!-- REQ-037 / Issue #3002 -->

Returns the stored irrigation demand of a site per planting run and day, and the rain of the last completed day. Backs the "Water balance" section of the site detail page. Any active tenant member (including the **Viewer** role) may read; an unknown site and a site of another tenant both answer `404`.

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/water-balance
```

**Response (200):** `SiteWaterBalanceResponse`

| Field | Type | Meaning |
|------|-----|----------|
| `timezone` | string | Time zone of the site (IANA) |
| `today` | string | Balance day, a UTC calendar day |
| `runs[]` | list | Per run with a computation of today: `run_key`, `run_name`, `run_status`, `location_key`, `location_name`, `balance_tier`, `fallback_reason`, `capacity_mm`, `days[]`. Empty without a run or as long as today is not computed |
| `balance_tier` | string \| null | `substrate_volume`, `soil_texture`, `site_default` or `fallback` (no store) |
| `fallback_reason` | string \| null | Only with `fallback`: `vessel`, `soilless` or `no_capacity` |
| `days[]` | list | Today first, then the following days (`is_lookahead: true`); with `fallback` today only. Per day `demand_date`, `et0_mm`, `etc_mm`, `et_method`, `quality`, `rain_inputs[]`, `store_start_mm`, `store_end_mm`, `net_demand_mm`, `recommended_volume_liters`, `computed_at` |
| `rain_inputs[]` | list | `day`, `amount_mm`, `origin` (`measured`, `forecast` or `gap` = no weather value, 0 mm) and `credited` (rain counts at this location) |
| `previous_day` | object | The site's previous local day, also without a run: `day`, `measured_mm`, `measured_source`, `forecast_mm`, `forecast_source`, `forecast_fetched_at` (UTC). A missing value is `null` |

The forecast value of the previous day is the last stored state of the active source with the highest priority; reanalysis data does not count.

---

## Live Sensor Readings of a Location, Site or Tank <!-- REQ-005 / Issue #977 -->

Reads the current states of every Home Assistant sensor attached to the element — storing nothing in the process. The endpoints live under the tenant-specific path `/api/v1/t/{tenant_slug}/` and require a valid JWT token; any active tenant member (including the **Viewer** role) may read.

```
GET /api/v1/t/{tenant_slug}/locations/{key}/sensors/live
GET /api/v1/t/{tenant_slug}/sites/{key}/sensors/live
GET /api/v1/t/{tenant_slug}/tanks/{key}/states/live
```

**Response (200):** `LiveStateResponse`

```json
{
  "readings": {
    "884210": {
      "sensor_key": "884210",
      "sensor_name": "Tent front",
      "metric_type": "temperature_celsius",
      "value": 21.4,
      "last_changed": "2026-08-06T05:12:44Z",
      "last_updated": "2026-08-06T05:12:44Z",
      "last_reported": "2026-08-06T06:03:01Z",
      "entity_id": "sensor.tent_front_temperature",
      "unit": "°C"
    },
    "884211": {
      "sensor_key": "884211",
      "sensor_name": "Tent back",
      "metric_type": "temperature_celsius",
      "value": 23.9,
      "last_changed": "2026-08-06T06:01:10Z",
      "last_updated": "2026-08-06T06:01:10Z",
      "last_reported": "2026-08-06T06:04:55Z",
      "entity_id": "sensor.tent_back_temperature",
      "unit": "°C"
    }
  },
  "values": {
    "temperature_celsius": {
      "sensor_key": "884211",
      "sensor_name": "Tent back",
      "metric_type": "temperature_celsius",
      "value": 23.9,
      "last_changed": "2026-08-06T06:01:10Z",
      "last_updated": "2026-08-06T06:01:10Z",
      "last_reported": "2026-08-06T06:04:55Z",
      "entity_id": "sensor.tent_back_temperature",
      "unit": "°C",
      "sensor_count": 2,
      "superseded_sensor_keys": ["884210"]
    }
  },
  "errors": [],
  "source": "ha_live"
}
```

| Field | Type | Meaning |
|------|-----|----------|
| `readings` | object | **The complete answer**, keyed by sensor key. One entry per sensor that answered — two sensors reporting the same metric are two entries |
| `values` | object | **Derived** single-value view, keyed by metric type. Never more complete than `readings` |
| `errors` | list | One entry per entity that could not be read (`entity_id`, `error`) |
| `source` | string | `ha_live`, or `unavailable` when Home Assistant is not configured at all |
| `message` | string \| null | Explanation for `source: "unavailable"` |

**Fields of a `readings` entry:**

| Field | Type | Meaning |
|------|-----|----------|
| `sensor_key` | string \| null | Document key of the sensor — the key the entry is filed under |
| `sensor_name` | string \| null | Display name of the sensor |
| `metric_type` | string \| null | What the sensor measures, verbatim as configured on the sensor |
| `value` | number | The current reading |
| `last_changed` / `last_updated` / `last_reported` | string \| null | Timestamps from Home Assistant. `last_reported` (Home Assistant 2024.6 and newer) is the most reliable one: it moves on every report, `last_changed` only when the value changes |
| `entity_id` | string \| null | The Home Assistant entity the value came from |
| `unit` | string \| null | Unit of the reading |

**Additional fields of a `values` entry:**

| Field | Type | Meaning |
|------|-----|----------|
| `sensor_count` | integer | How many sensors answered this metric. `1` means nothing was left out |
| `superseded_sensor_keys` | list | Keys of the readings this view does **not** show — look them up in `readings` |

### Selection Rule of the Single-Value View

When several sensors measure the same quantity, `values` shows **the freshest reading**. The measurement instant is read in the order `last_reported` → `last_updated` → `last_changed`; a reading without any timestamp ranks last, and ties are broken by the smaller sensor key. The view is therefore independent of the order the sensors arrive in from the database.

Anyone who needs a different answer reads `readings` and decides for themselves. The frost warning does exactly that: it evaluates **the coldest** air temperature of the location, because a warning reporting the warm edge of the tent would be silent at the cold end.

!!! info "API only / operator configuration: `values` is derived, not authoritative"
    Existing integrations reading `values` keep working unchanged — the map keeps its key and its field names. It is explicitly a summary, though: as long as `sensor_count` is greater than `1` there is more to see, and `readings` shows it. <!-- Issue #977 -->

---

## Site Climate Normals (NASA POWER) <!-- REQ-041 -->

Returns a site's long-term monthly climate normals for the "Climate at the Site" section of the site detail page. The endpoint lives under the tenant-specific path `/api/v1/t/{tenant_slug}/` and requires a valid JWT token; any active tenant member (including the **Viewer** role) may read. Site ownership is verified server-side (404 unknown / 403 foreign). The endpoint is **graceful**: if no climate normals exist yet for an owned site (background fetch not yet run), it returns an empty `normals` list instead of an error.

### Retrieve a Site's Climate Normals

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/climate-normals
```

**Response (200):** `SiteClimateResponse`

```json
{
  "site_key": "sites/42",
  "normals": [
    {
      "source": "nasa-power",
      "attribution": "Klima- und Strahlungsdaten: NASA POWER (power.larc.nasa.gov)",
      "period_start_year": 1991,
      "period_end_year": 2020,
      "monthly_temp_min_c": [-3.1, -2.6, 0.4, 3.8, 8.2, 11.4, 13.1, 12.8, 9.6, 5.7, 1.3, -1.9],
      "monthly_temp_max_c": [2.4, 3.9, 8.1, 13.2, 18.0, 21.3, 23.6, 23.2, 18.9, 13.1, 7.0, 3.2],
      "monthly_temp_avg_c": [-0.4, 0.6, 4.2, 8.5, 13.1, 16.4, 18.4, 18.0, 14.2, 9.4, 4.1, 0.6],
      "monthly_precip_mm": [42.0, 33.0, 40.0, 37.0, 55.0, 68.0, 62.0, 58.0, 45.0, 39.0, 48.0, 47.0],
      "monthly_solar_mj_m2": [4.1, 7.2, 11.5, 16.3, 19.8, 21.0, 20.4, 17.6, 12.5, 7.4, 4.0, 3.1],
      "coldest_month_min_c": -3.1,
      "annual_temp_avg_c": 8.9,
      "annual_precip_mm": 574.0,
      "fetched_at": "2026-07-01T03:12:00Z"
    }
  ]
}
```

| Field | Type | Meaning |
|------|-----|----------|
| `normals` | list | One entry per contributing source; currently only `nasa-power`. Empty as long as the monthly background fetch hasn't run yet for this site. |
| `source` | string | Provenance identifier of the entry (`nasa-power`) |
| `attribution` | string | The source's license/attribution notice (mandatory CC-BY notice), meant for display directly next to the data |
| `period_start_year` / `period_end_year` | number \| null | Reference period of the climate normal (e.g. `1991`–`2020`) |
| `monthly_temp_min_c` / `monthly_temp_max_c` / `monthly_temp_avg_c` | list[12] | Monthly minimum, maximum, and average temperature, index 0 = January |
| `monthly_precip_mm` | list[12] | Monthly precipitation in mm |
| `monthly_solar_mj_m2` | list[12] | Monthly solar radiation in MJ/m² |
| `coldest_month_min_c` | number \| null | Minimum of the coldest month — an input for the [automatic hardiness-zone derivation](#hardiness-zones-usda) |
| `annual_temp_avg_c` / `annual_precip_mm` | number \| null | Annual average / annual total |
| `fetched_at` | datetime | Time this record was last fetched from the source |

!!! info "API only: triggering climate normals manually"
    There is no dedicated endpoint to manually trigger the fetch for a single site. Population runs exclusively via the monthly Celery task `app.tasks.climate_tasks.fetch_climate_normals` (operator configuration, see [Environment Variables — Climate Normals](environment-variables.md#climate-normals-nasa-power)). <!-- REQ-041 -->

### See Also

- [Climate at the Site — User Guide](../user-guide/weather-sources.md#climate-at-the-site)
- [Environment Variables — Climate Normals (NASA POWER)](environment-variables.md#climate-normals-nasa-power)

---

## Hardiness Zones (USDA) <!-- REQ-039 --> {#hardiness-zones-usda}

Automatic derivation of a site's USDA hardiness zone from its [climate normals](#site-climate-normals-nasa-power) (coldest monthly mean minimum temperature), following the license-free USDA zone schema (26 half-zones `1a`–`13b`, no proprietary USDA/PHZM/PRISM map data). Replaces the free-text `Site.climate_zone` field for the traffic-light comparison, which is kept for compatibility and synced on every write (see [Choosing or clearing the zone](#choosing-or-clearing-the-hardiness-zone)). Feeds the [hardiness traffic light](../user-guide/overwintering.md) for perennial plants. <!-- REQ-039 -->

The global catalog is reference data (like botanical families) and lives without a tenant prefix under `/api/v1/hardiness-zones`; per-site derivation and read access are tenant-scoped under `/api/v1/t/{tenant_slug}/sites/{site_key}/`. All endpoints require a valid JWT token.

### Listing the Global Zone Catalog

```
GET /api/v1/hardiness-zones
```

**Response (200):** A list of `HardinessZoneResponse`, coldest zone first.

```json
[
  {
    "zone": "7a",
    "zone_number": 7,
    "subzone": "a",
    "temp_min_c": -17.7,
    "temp_max_c": -15.0,
    "temp_min_f": 0.0,
    "temp_max_f": 5.0,
    "description_de": "Mild-gemäßigtes Klima weiter Tieflandregionen. Günstige Zone für die Freilandkultur der meisten winterharten Stauden und Gehölze.",
    "representative_regions_de": ["Norddeutsches Tiefland", "Wiener Becken", "Genferseeregion"],
    "typical_last_frost_md": "05-08",
    "typical_first_frost_md": "10-20"
  }
]
```

Only the DACH-relevant zones `5a`–`9a` carry curated German descriptions and example regions; all other zones across the worldwide `1a`–`13b` spectrum have a generic description with no `representative_regions_de`.

### Retrieving a Single Zone

```
GET /api/v1/hardiness-zones/{zone}
```

**Path parameter:** `zone` — the zone label in `<number><a|b>` format, e.g. `7a`.

**Error codes:** `404` when `zone` isn't a valid label in the catalog.

### Reading a Site's Hardiness Zone

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/hardiness
```

Any active tenant member (including the **Viewer** role) may read. Site ownership is verified server-side (404 for an unknown/foreign site).

**Response (200):** `SiteHardinessResponse`

```json
{
  "site_key": "sites/42",
  "hardiness_zone": "7a",
  "hardiness_zone_source": "derived_gps",
  "hardiness_zone_resolved_at": "2026-07-01T05:00:00Z",
  "mean_annual_minimum_c": -17.2,
  "last_frost_date_avg": "2026-05-08",
  "first_frost_date_avg": "2026-10-20",
  "zone": { "zone": "7a", "...": "full catalog entry, as above" }
}
```

`hardiness_zone_source` ∈ `manual` (never overwritten automatically), `derived_gps` (derived from climate normals). The values `derived_postal` and `frostline_us` are reserved for future, not-yet-implemented derivation paths.

### Re-Deriving a Site's Hardiness Zone

```
POST /api/v1/t/{tenant_slug}/sites/{site_key}/resolve-hardiness-zone
```

**Query parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `force` | boolean | `false` | When `true`, discards an already **manually** set zone as well and re-derives it from the climate normals. |

Without `force=true`, a manually set zone (`hardiness_zone_source: manual`) is left untouched — the endpoint then returns the existing zone unchanged. It also pre-fills the site's frost reference dates (`last_frost_date_avg`, `first_frost_date_avg`) from the derived zone's catalog entry, when not already set. A chosen zone that only `climate_zone` holds so far is taken over as `hardiness_zone` with the origin `manual`. Text in `climate_zone` that is not a zone survives a derivation.

**Response (200):** `SiteHardinessResponse` (see above).

**Error codes:**

| HTTP status | Meaning |
|-------------|---------|
| `404` | Site not found or doesn't belong to the tenant |
| `422` | No climate normals with a usable minimum temperature exist yet for the site (`VALIDATION_ERROR`) — [climate normals](#site-climate-normals-nasa-power) must be fetched for the site first |

!!! info "API only: hardiness-zone operation"
    Neither a button to trigger an immediate re-derivation nor a display of the derived zone with its provenance are wired into the site form of the web interface yet. Independent of that, the automatic derivation already runs fully automatically in the background via a quarterly Celery task (see [Environment Variables — Hardiness Zones](environment-variables.md#hardiness-zones-usda)); the endpoint documented here is for triggering an immediate manual re-derivation. <!-- REQ-039 -->

### See Also

- [Climate Zones & Hardiness — User Guide](../guides/climate-zones.md)
- [Overwintering — User Guide](../user-guide/overwintering.md)
- [Site Climate Normals (NASA POWER)](#site-climate-normals-nasa-power)
- [Environment Variables — Hardiness Zones](environment-variables.md#hardiness-zones-usda)

---

## Planting Runs: Undo the Last Phase Change

`POST /api/v1/t/{tenant_slug}/planting-runs/{key}/phase-transitions/undo` undoes the last phase change of a run, within 24 hours and only with the role `lead`. The request has no body. The run and the plants that moved with it continue the previous phase with its original start. <!-- REQ-013 §4.3b / Issue #3420 -->

```json
{
  "run_key": "815",
  "undone_phase_name": "flowering",
  "restored_phase_key": "2301",
  "restored_phase_name": "vegetative",
  "restored_phase_started_at": "2026-05-01T09:00:00+00:00",
  "undone_at": "2026-06-01T11:30:00+00:00",
  "restored_plant_keys": ["4709", "4710"],
  "returned_task_keys": ["9021"]
}
```

`returned_task_keys` names the tasks the change had started and that now wait again.

| Status | Meaning |
|--------|---------|
| `403` | The role is not `lead` |
| `404` | The run does not exist in this tenant |
| `409` | The run was changed at the same time |
| `422` | `run.undo_<reason>`, nothing was changed. Reasons: `run_ended`, `already_undone`, `nothing_to_undo`, `not_recorded`, `expired`, `phase_changed`, `plant_left`, `data_recorded`, `task_changed` |

For `run.undo_data_recorded`, `details[0].records` names what was recorded since the change: `harvest_batch`, `harvest_observation`, `treatment`, `measurement`.

`GET /api/v1/t/{tenant_slug}/planting-runs/{key}` returns the field `phase_undo` for this (`null` for planned runs and in the list):

| Field | Meaning |
|-------|---------|
| `available` | Whether the change can be undone now, regardless of your own role |
| `available_until` | End of the period, otherwise `null` |
| `unavailable_reason` | Reason as above, without `run.undo_` |
| `undoes_phase_name`, `restores_phase_name`, `moved_plant_count` | What the undo would do |
| `last_undo` | The latest undo: `undone_at`, `undone_by` (display name), `undone_phase_name` |

`GET /api/v1/plant-instances/{plant_key}/phases/history` leaves undone entries out. With `include_undone=true` they are listed with `undone_at` set.

If somebody changes the run or one of its plants at the same time, `transition`, `detach` and editing or deleting a history entry answer `409` as well. Read the current state and repeat the request. `create-plants`, `adopt-plants` and `batch-remove` answer `409` when the status of the run no longer allows them. <!-- REQ-013 §4.3c / Issue #3440 -->

`create-plants` stores all plants and the start of the run together. If it fails, nothing is stored, the run stays `planned`, and you can repeat the request. If two people send it at the same time, the plants are created once; the second request ends with `409`. <!-- REQ-013 §4.3c / Issue #3444 -->

`adopt-plants` also accepts plants that were detached from a run that is still active. A plant that returns to the run it was detached from no longer counts as detached there and does not raise `actual_quantity` again.

These requests handle one plant after another. With a `409`, part of the work may already be stored:

| Request | What may already be stored | Before you repeat it |
|---------|----------------------------|----------------------|
| `PATCH …/planting-runs/{key}/batch-update-phase-dates` | The new dates of the first plants | Nothing, you can repeat the same request. |
| `POST …/harvest/runs/{run_key}/complete` | The completed harvest of the first plants | Nothing, completed plants are skipped. |

`POST …/harvest/plants/{plant_key}/complete` answers `409` as well when the phase of the plant changes at the same time.

---

## Plant instances: history {#plant-history}

```
GET  /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline            # events of a plant, newest first (every member)
POST /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline/backfill   # add earlier entries (role grower and up)
GET   /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline/events/{event_key}   # one event (every member)
PATCH /api/v1/t/{tenant_slug}/plant-instances/{key}/timeline/events/{event_key}   # who may see it (role grower and up)
```

The `GET` writes nothing. If the plant has no complete history yet, reading the first page queues a background run at most once a day; the added events (`origin = backfill`) appear after it.

`POST …/backfill?dry_run=true` answers `200` with `total`, `by_type` and `left_out` (entries that cannot be assigned to the plant for certain) and starts nothing. Without `dry_run` it answers `202` once the run is queued.

| Status | `error_code` | Meaning |
|--------|--------------|---------|
| `403` | `FORBIDDEN` | Viewer role |
| `404` | `ENTITY_NOT_FOUND` | Plant unknown or in another garden |
| `409` | `timeline.backfill_running` | A run for this plant is already active |
| `429` | – | More than `RATE_LIMIT_TIMELINE_BACKFILL` runs in the garden (default 20 an hour); previews do not count |
| `503` | `timeline.backfill_unavailable` | The run could not be queued, or counting took too long |

## Plant instances: profile {#plant-profile}

A garden can give one of its plants a profile with its own name, text and address. <!-- REQ-055 §9, F-39 --> Every route needs a sign-in and lies under `/api/v1/t/{tenant_slug}`.

| Method | Path | Effect | From role |
|--------|------|--------|-----------|
| `GET` | `/identities` | the garden's profiles by name; filters `status` and `visibility`, plus `offset` and `limit` | viewer |
| `GET` | `/identities/slug-suggestions?display_name=&species_key=` | three free addresses | grower |
| `GET` | `/plant-instances/{key}/identity` | the plant's profile | viewer |
| `GET` | `/plant-instances/{key}/identity/preview` | show what the public page would show; `visibility` chooses the level (`unlisted` when left out). With `display_name` also before the plant has a profile | viewer |
| `GET` | `/plant-instances/{key}/identity/preview/events` | show which events the public page would show at the level `visibility` | viewer |
| `GET` | `/plant-instances/{key}/identity/views` | how often the profile was looked at: `{"total": 128, "days": [{"day": "2026-10-04", "count": 4}]}` | grower |
| `GET` | `/plant-instances/{key}/identity/year-review?year=` | a year of the plant in numbers; without `year` the running one | viewer |
| `GET` | `/plant-instances/{key}/identity/before-after` | the oldest and the newest photo the profile shows | viewer |
| `GET` | `/plant-instances/{key}/identity/policy` | the rules: what the profile shows by itself for each kind of event | viewer |
| `PUT` | `/plant-instances/{key}/identity/policy` | set all rules; `show_own_actions_immediately` is required; a kind you leave out gets `none`; send the `revision` you read as `base_revision`, `409 WRITE_CONFLICT` when somebody changed the rules meanwhile | grower |
| `POST` | `/plant-instances/{key}/identity/policy/reset` | back to the default rules; levels chosen for single events stay; needs `base_revision` too | grower |
| `GET` | `/plant-instances/{key}/identity/start` | what a new profile starts with: name, "since", number of photos and waterings (`null` when counting takes too long) and, in `visibility_restriction`, why no level above the garden is possible: as below, plus `operator_blocked` when an earlier profile of the plant was blocked. At most 30 requests a minute | viewer |
| `GET` | `/plant-instances/{key}/identity/nudge` | whether the app should point the person to the profile (`is_due`); only where the profile could be shared | viewer |
| `POST` | `/plant-instances/{key}/identity/nudge/dismiss` | do not point to it again (`204`); holds for the account and this plant. An API key restricted to one garden gets `403` | grower |
| `POST` | `/plant-instances/{key}/identity` | create a profile (`201`); every field is optional | grower |
| `PATCH` | `/plant-instances/{key}/identity` | change only the fields sent; `null` empties a field that can be empty | grower |
| `PUT` | `/plant-instances/{key}/identity/slug` | change the address: `{"public_slug": "…", "old_slug_mode": "redirect"}`. `redirect` forwards the old one for a year, `invalidate` blocks it at once for 90 days | grower |
| `PUT` | `/plant-instances/{key}/identity/visibility` | choose a level: `{"visibility": "internal", "allow_indexing": false}` | grower |
| `POST` | `/plant-instances/{key}/identity/status` | `paused`, `active` or `archived` | grower |
| `GET` | `/plant-instances/{key}/identity/share-link` | show the link to pass on and whether the profile can be seen right now | grower |
| `POST` | `/plant-instances/{key}/identity/link/rotate` | renew the secret part of the link (`unlisted` only); the old link and the old image addresses end at once | grower |
| `DELETE` | `/plant-instances/{key}/identity` | delete for good (`204`): `confirm_slug` and the confirmation `plant_identity_deletion`, see [Authentication](../api/authentication.md) | lead |

A new profile is active and visible in its own garden only. Without `display_name` it is called like the plant, else like its species; without `public_slug` the address is made from both names (this counts like an answer "taken", see `429`). An address has 3 to 40 characters: lower-case letters, digits and single hyphens. It is unique across the installation.

Texts hold no control characters and none that reverse the reading direction; only `bio` may have line breaks. The name of the profile and of a link show at least one visible character. A link must lead to a website with `https://`. Spaces, `\`, `"`, `<`, `>`, a user name, IP addresses and names in a local network (`localhost`, `.local`, `.internal`, `.lan`, `fritz.box` and the like) are refused.

The response names the level that was chosen (`visibility`), the one that applies (`effective_visibility`) and, in `visibility_restriction`, why the two differ: `regulated_species` for cannabis, `public_profiles_disabled` when the installation shows no profiles, and `not_confirmed` when the level was chosen before the operator last switched public profiles on. In that last case choose the same level again.

In the app all of this is in the ["Profile" tab](../user-guide/plant-profiles.md).

**Profile photo and title image.** `avatar_attachment_id` and `header_attachment_id` take the key of a photo of this plant: one from its gallery or from its diary. Any other image, also one of another plant or another garden, gets `404 attachment.not_found`. When you create a profile without `avatar_attachment_id`, it takes the plant's cover photo; `null` leaves the profile photo empty. When you delete the photo, the field is cleared. When a change sends the image that is already set, the API does not check it again.

**Public images.** `GET /api/v1/public/media/{opaque}` delivers an image of a profile without sign-in, once the profile's page is public. The address is in `profile` as `avatar_url` or `header_url`. It is encrypted and tells neither garden nor photo nor person. Only the reduced version is delivered (profile photo 512, title image 1280 pixels, WebP), without capture data such as GPS, never the original. While there is no reduced version, the route answers `404`; HEIC photos never get one, so they have no public address. When you make the profile internal again, pause or delete it, change its address, or the operator blocks it, the old image address stops working at once. A browser may still show an image it has loaded for five minutes (`Cache-Control: public, max-age=300`). Every address with nothing to see behind it gets the same answer, `404 public_media.not_found`, also when something fails in the server. `HEAD` answers like `GET`, without the image.

**Preview.** `GET …/identity/preview` changes nothing and carries `is_preview: true`. `profile` holds only what is meant for people outside the garden: names, texts, "since" and the lifespan as exact as you chose with `since_precision`, the place only in your own words and only if `location_disclosure` is not `none`, and the links. Keys, garden, location, readings and people are never in it. The preview also works when the installation shows no public profiles. If the page would show nothing, `profile` is `null` and `hidden_because` gives the reason: `internal`, `suspended` or `regulated_species`. Whether the level applies already is what `visibility_restriction` of the profile says. `withheld_names` lists names of your own species or cultivar that are missing on the page because they raise a hint nobody confirmed; choose the level again and the application asks about them. When an image is set, `member_avatar_url` or `member_header_url` stands beside `profile`: these addresses need your sign-in, because the public ones work only once the profile can be seen.

**Views, year in review, before and after.** <!-- REQ-055 PS-UX-016 to -018, F-45 --> `views` counts views, not people: opening your own link counts too. The link preview in a messenger does not. Only the day (UTC) and the number are stored, never anything about who opened the profile. The last 30 days are listed in `days` (fewer if the operator sets it so), older ones are only part of `total`.

`year-review` counts how often you watered (`watering_count`), how many new leaves (`new_leaf_count`) and how many gallery photos (`photo_count`) were added. Watering with fertilizer does not count. `review` is `null` when none of it happened in that year. The public page shows the last whole year only (`public_year`): from the numbers of a running year, strangers could tell on which days you water.

`before-after` only takes photos of events the profile shows. `pair` is `null` when there are no two such photos of different days, or when only your garden sees the profile.

The public page shows the review and the comparison only once you switch them on with `PATCH …/identity`: `show_year_review` and `show_before_after`, both `false` otherwise. While a profile is paused, blocked or archived, it counts no views and has neither review nor comparison.

**Photo to profile.** `POST …/plant-instances/{key}/photos` also answers with `profile_event`. When its `effective_visibility` is `public`, the photo is on the shared profile already. Otherwise you release it with `PATCH …/timeline/events/{event_key}`. `profile_event` is `null` as long as the photo is not in the timeline. The image description the profile uses for it is `photo_alt_text` in the preview.

**What appears on the profile.** Every event in the timeline carries `visibility`, `visibility_set_by_hand`, `effective_visibility` and `hidden_because`. It appears when one of these holds:

1. You released it: `PATCH …/timeline/events/{event_key}` with `{"visibility": "public"}`. Your choice wins over every rule, also with `internal`; `null` leaves the event to the rule again. Events that were added later or imported appear only this way. The release covers the photos the event has now: when one is added later, release it again.
2. It is a photo or a milestone somebody signed in recorded themselves with only their own photos and while the profile could really be seen, so for example not while it was blocked. `"show_own_actions_immediately": false` in the rules turns this off. A photo sent with an API key does not count.
3. The rule for its kind is `auto`. With `review` and `none` it does not appear.

What is recorded while the profile is paused, blocked or archived waits: no rule shows it, not even after you resume, until you release it by itself. `hidden_because` then says `waiting`. What was visible before stays visible. When you remove the plant from the garden, its profile goes to the archive, and that last event waits too.

An event is never more visible than the profile. If the profile has a lower level, that is no error: your choice is stored and applies once you share the profile. If there is no profile yet, or something about it is just changing, the release answers `409` and stores nothing. `followers` acts like `internal` until an account can be linked.

```json
{
  "rules": {"new_leaf": {"mode": "auto", "disclose": ["leaf_length_cm", "title"]}},
  "show_own_actions_immediately": true,
  "base_revision": 3
}
```

`disclose` releases details of a kind; `disclosable` lists the possible ones. When a released text looks like an address or names a member, the profile leaves it out and `withheld_texts` names it. `PATCH` to `public` then answers `409 identity.text_hints`, and you can confirm the text with `confirm_hints`. This stays so when the member leaves the garden, deletes the account or changes their name: the text is missing until somebody confirms it. What was confirmed before stays visible. If you delete the profile, the next one asks about all these texts again. The texts of the profile itself, such as `bio`, ask before you share it too. An account can change its display name at most ten times a day (`RATE_LIMIT_DISPLAY_NAME_CHANGES`); after that `PATCH /api/v1/users/me` answers `429 RATE_LIMIT_EXCEEDED`.

| Status | `error_code` | Meaning |
|--------|--------------|---------|
| `404` | `event.not_found` | This plant in this garden has no such event |
| `409` | `identity.text_hints` | A released text may say too much |
| `409` | `WRITE_CONFLICT` | The plant has no profile, or the profile or the photos of the event have just changed; nothing was stored |
| `422` | `policy.unknown_event_type` | There is no such kind of event |
| `422` | `policy.field_not_disclosable` | This detail cannot be released |

**Hints about texts.** Before more people see a profile, and when you change a text of a profile that is already visible outside the garden, the application checks the name, description, surroundings, origin, the names of the links, the place as soon as the profile shows it, and the names your garden itself gave the species or cultivar (`scientific_name`, `common_name`, `cultivar`). It does not check names from the shared catalogue. If it finds something, it answers `409 identity.text_hints`. For each finding, `details` names the field, a checksum of the whole text in `digest` and the kind in `hint`: `address` (looks like an address), `person_name` (name of a person from the garden), `outside_link` (web or e-mail address that is not one of the profile's links) or `blocked_term` (a term from the operator's list). The response does not say which word is meant. To keep the text, send the same request with `confirm_hints` and the `field`, `hint` and `digest` of every finding, for example `"confirm_hints": [{"field": "bio", "hint": "person_name", "digest": "9f86d081884c7d65"}]`. This confirms exactly that text: if somebody changed it meanwhile, or there is another finding, the application asks again with the whole list.

The check can be wrong and misses some things; read your texts once more yourself. It does not recognise, for example:

- `8001 Zürich` without a country prefix, `Straße des 17. Juni 135`, `Alter Markt 5`, house numbers in words, and coordinates,
- names with fewer than three letters, nicknames and short forms, and names of people who have no account in the garden,
- names that are also an everyday word ("Klein", "Green", "Rose") when they stand alone in lower case; at the start of a sentence, on the other hand, the application also asks about the everyday word,
- account names without a server (`@mona`) and web addresses with a rare ending without `https://`.

If somebody changes the name of your own species or cultivar while the profile is visible, and the new name raises a hint, it is missing on the page until you confirm it.

When you remove the plant from the garden, its profile is archived. When you delete the plant or the profile, only the blocked address remains. All releases of single events end with the profile: a new profile of the same plant shows none of them until you release them again.

In light mode nobody signs in. There the typed address (`confirm_slug`) is enough to delete, because there is no sign-in you could confirm.

When the operator has blocked a profile (`suspended`), you can change its texts, lower its level and delete it, but not change its address. After the deletion the plant stays blocked: a new profile starts as `suspended` again.

| Status | `error_code` | Meaning |
|--------|--------------|---------|
| `404` | `identity.not_found` | The plant has no profile |
| `404` | `ENTITY_NOT_FOUND` | Plant unknown or in another garden |
| `409` | `identity.already_exists` | The plant already has a profile |
| `409` | `identity.slug_taken` | The address is taken or blocked; `details` names three free ones. The response does not say who has it |
| `409` | `identity.text_hints` | A text other people could read may say too much; `confirm_hints` keeps it as it is |
| `422` | `identity.slug_invalid`, `identity.slug_reserved` | The address has the wrong form or is reserved |
| `422` | `PLANT_IDENTITY_LIMIT_REACHED` | The garden has as many profiles as its plan allows |
| `422` | `PLANT_IDENTITY_ADDRESS_LIMIT_REACHED` | Deleted profiles of the garden still hold as many addresses as it may have profiles. Some become free 90 days after a deletion |
| `422` | `identity.plant_removed` | The plant is no longer in the garden |
| `422` | `identity.invalid_transition` | There is no such change of status, or the operator has blocked the profile |
| `422` | `identity.regulated_species`, `identity.public_profiles_disabled` | This level is not allowed |
| `422` | `identity.not_unlisted` | Only the link of a profile with the level `unlisted` has a secret part |
| `422` | `identity.confirm_slug_mismatch` | The address typed is not the profile's |
| `429` | `identity.slug_check_limit` | 30 times within an hour an address was taken or a proposed one was used (`RATE_LIMIT_IDENTITY_SLUG_TAKEN`) |
| `429` | | Created or changed profiles more than 120 times in an hour (`RATE_LIMIT_IDENTITY_CHANGES`) |
| `429` | `identity.slug_change_limit` | More than three changes of address in 30 days |

### Public page {#public-plant-profile}

These routes need no sign-in, read no cookies and set none. <!-- REQ-055 §23.6, F-42 -->

| Method | Path | Effect |
|--------|------|--------|
| `GET` | `/api/v1/public/plants/{address}` | the profile as the preview shows it; also `year_review` and `before_after` when the garden switched them on and there is something to show, otherwise the fields are missing |
| `GET` | `/api/v1/public/plants/{address}/events` | the released events, latest day first: sentence, day, photos and whether it happened automatically. Never a time of day or a name. `limit` (1-50, default 20), `cursor`, `lang` (`de`, `en`); at most the latest 1000 |
| `POST` | `/api/v1/public/plants/{address}/report` | report a profile to the operator: `{"reason": "spam", "message": "…"}` (`202`) |
| `GET` | `/p/{address}` | the page you pass on; a messenger reads name and picture from it. Search engines are turned away unless the garden let them in with `allow_indexing` for a profile of the level `public` |

`{address}` is the address of the profile, with the secret part for the level `unlisted`: `mona-monstera~3f0c…`. An earlier address forwards with `301` as long as the target can be seen. If the profile is `unlisted`, it needs the valid secret part too.

In every other case the answer is the same `404 public_profile.not_found` with the same headers: an unknown address, visible in its garden only, blocked, deleted, cannabis, a wrong secret part, or public profiles switched off. A failure in the server looks the same, and so does a longer address such as `/p/mona/`.

A report gets the same answer for every address. A mail is sent only when the reporting person can see the profile. Reasons are `illegal_content`, `personal_data`, `harassment`, `spam`, `copyright` and `other`; the text has at most 1,000 characters. The mail names address, reason and text. Kamerplanter stores nothing about the reporting person.

| Status | `error_code` | Meaning |
|--------|--------------|---------|
| `429` | `public.rate_limited` | Too many requests from you or from everybody together. It says nothing about whether the profile exists |
| `429` | `public.report_limited` | Too many reports in one day |
| `503` | `public.reports_unavailable` | The installation takes no reports |

### Block a profile (operator)

For platform admins only, in full and in light mode. <!-- REQ-055 §9.5, F-42 -->

| Method | Path | Effect |
|--------|------|--------|
| `GET` | `/api/v1/admin/plant-profiles` | blocked profiles; with `?address=` the profile at an address, capital letters count as small ones |
| `POST` | `/api/v1/admin/plant-profiles/{key}/block` | block; `reason` as for a report |
| `POST` | `/api/v1/admin/plant-profiles/{key}/release` | lift the block, the profile is back in the state before it; `reason`: `resolved`, `mistake` or `other` |

Blocking and lifting need the confirmation `plant_identity_moderation`, see [Authentication](../api/authentication.md); in light mode there is none. The response names key, address and state, but neither texts nor garden.

## Linked accounts {#linked-accounts}

Accounts at other services that a garden linked for a plant (`scope: identity`) or for itself (`scope: tenant`). Path: `/api/v1/t/{tenant_slug}/social/`. <!-- REQ-055 §23.5, F-46 -->

!!! warning "Not yet implemented"
    Linking an account does not work yet; the way through the sign-in at the service follows. Until then the lists are empty.

| Method | Path | Effect | Role |
|--------|------|--------|------|
| `GET` | `/providers` | `{"enabled": false, "providers": []}`: whether accounts can be linked, and at which services. Always answers, also while it is off | viewer |
| `GET` | `/connections` | all linked accounts of the garden with account name, server and state, including those disconnected in the last 30 days | viewer |
| `GET` | `/connections/{key}` | one of them | viewer |
| `POST` | `/connections/{key}/pause` and `/resume` | pause and continue; a second time changes nothing | grower; `tenant`: lead |
| `POST` | `/{provider}/disconnect` | disconnect: `{"connection_key": "…"}` | whoever linked the account (while a grower) and the lead; `tenant`: the lead only, with the confirmation `social_connection_disconnect`, see [Authentication](../api/authentication.md) |

The permission the service granted is in no response. On disconnecting, Kamerplanter destroys it at once and then asks the service to withdraw it. If the service does not confirm that, the response says `"status_reason": "remote_revoke_failed"`: withdraw it yourself then, in the settings of your account there. If the stored entry is damaged, it is missing from the list; you can disconnect it all the same, and the answer is `204` without content then.

With `SOCIAL_ENABLED=false` every path except `/providers` answers `404`; in light mode the writing ones answer `403`. Error codes: `connection.not_found` (`404`, also for an account of another garden), `connection.revoked` (`409`, already disconnected), `connection.invalid_transition` (`422`, for example continuing a pause nobody began by hand).

## Plant Instances: Removal with Ending Type & Survival Statistics

All endpoints are located under the tenant-scoped path `/api/v1/t/{tenant_slug}/plant-instances/` and require a valid JWT token. <!-- REQ-003 E5/G1 -->

### Remove a Plant (with Optional Ending Classification)

Removes a plant instance. The request body is optional and backward compatible: an empty body (or no body at all) matches the previous plain removal without classification.

```
POST /api/v1/t/{tenant_slug}/plant-instances/{key}/remove
```

**Request body (optional):**

```json
{
  "termination_type": "died",
  "termination_cause": "pest"
}
```

| Field | Type | Required | Values |
|------|-----|---------|-------|
| `termination_type` | string \| null | No | `harvested`, `senesced`, `died`, `cancelled` |
| `termination_cause` | string \| null | No — only valid together with `termination_type: "died"` | `disease`, `pest`, `frost`, `heat`, `drought`, `waterlogging`, `neglect`, `mechanical`, `unknown` |

**Behaviour:**

- Without a body, or with `termination_type: null`: plain removal, as before these fields were introduced — `removed_on` is set, no further classification.
- With `termination_type: "died"`: the current growth phase is **frozen** via the phase-transition engine (the open phase-history entry is closed without triggering a senescence transition), and `termination_cause` is recorded for the loss-cause analysis.
- For any `termination_type` value: open tasks and care reminders for the plant are removed from the queue; completed/skipped tasks remain as history.

**Response (200):** `PlantResponse` — now additionally includes the `termination_type` and `termination_cause` fields (both `null` when not classified).

**Error codes:**

| HTTP status | Meaning |
|-------------|----------|
| `404` | Plant instance not found or does not belong to the tenant |
| `409` | The phase of the plant was changed at the same time; read the current state and repeat the request |
| `422` | `termination_cause` set but `termination_type` is not `died` (`VALIDATION_ERROR`) |

**Example — loss due to pest infestation:**

```bash
curl -X POST \
  "https://api.example.com/api/v1/t/my-garden/plant-instances/plant_instances/101/remove" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"termination_type": "died", "termination_cause": "pest"}'
```

### Get Survival Statistics

Returns a tenant-wide analysis of all plant instances: survival rate, breakdown by ending type, by growth phase (unplanned losses only), and by loss cause.

```
GET /api/v1/t/{tenant_slug}/plant-instances/survival-stats
```

**Response (200):**

```json
{
  "total": 42,
  "terminated": 18,
  "active": 24,
  "died": 3,
  "survived": 39,
  "survival_rate": 0.9286,
  "by_termination_type": [
    { "termination_type": "harvested", "count": 12 },
    { "termination_type": "died", "count": 3 },
    { "termination_type": "cancelled", "count": 2 },
    { "termination_type": "senesced", "count": 1 }
  ],
  "by_termination_cause": [
    { "termination_cause": "pest", "count": 2 },
    { "termination_cause": "frost", "count": 1 }
  ],
  "loss_by_phase": [
    { "phase_name": "seedling", "count": 2 },
    { "phase_name": "vegetative", "count": 1 }
  ]
}
```

`survived` counts every plant that was **not** an unplanned loss — harvested, naturally senesced, cancelled and still-active plants all count as survived; only `termination_type: "died"` counts as a loss. `loss_by_phase` is aggregated by the resolved phase **name** (not the phase key), so the same canonical phase across different species is summed together, and sorted in descending order by count.

!!! note "Route ordering"
    `/survival-stats` is declared **before** `/{key}` in the router so the literal path is not accidentally captured as a plant key.

### See Also

- [Growth Phases — User Guide: Removing a Plant](../user-guide/growth-phases.md#pflanze-entfernen)
- [Growth Phases — User Guide: Survival Rate and Loss-Cause Analysis](../user-guide/growth-phases.md#ueberlebensrate-verlustursachen)

---

## Plant Instances: Pup Ancestry (`mother_key`)

When a monocarpic mother plant automatically transitions into its final flowering phase, Kamerplanter automatically creates a new plant instance (the pup) and links it to the mother plant. <!-- REQ-003 D10 / REQ-017 -->

### Additional Field in the Plant Instance Response

```
GET /api/v1/t/{tenant_slug}/plant-instances/{key}
```

`PlantResponse` now additionally includes:

| Field | Type | Meaning |
|------|-----|----------|
| `mother_key` | string \| null | Key of the mother plant this instance descended from as a pup. `null` for directly created plants. |

The authoritative ancestry relationship is additionally stored as a `descended_from` graph edge (pup → mother); `mother_key` mirrors it for cheap frontend access without requiring a graph-traversal query.

### Trigger and Behaviour

- The automatic pup spawn is triggered as soon as a plant species configured as monocarpic (`flowering_strategy: "monocarpic"`) automatically transitions into one of its terminal reproductive phases (flowering, fruiting, or ripening).
- Exactly one new plant instance is created; re-evaluating the same transition does **not** create a second pup (idempotent — guarded by the pup's `descended_from` edge; cuttings of the mother recorded by hand do not count).
- The pup inherits `tenant_key`, `species_key`, `cultivar_key`, and the mother's location, **but no slot** (`slot_key: null`) — the mother plant keeps its slot while it senesces. Its `planted_on` is set to the transition date.
- In addition to the edge, a `PropagationEvent` with `method: "clone"` is persisted (mother → pup).

!!! note "No dedicated endpoint, no manual trigger"
    The pup spawn is a side effect of the automatic phase transition (see [Growth Phases — Automatic Phase Transitions](../user-guide/growth-phases.md#automatic-phase-transitions)) and has **no** dedicated REST endpoint for manual triggering or for querying propagation history. The full propagation API (ancestry traversal, listing propagation events per plant) remains REQ-017 follow-up work. <!-- REQ-017 -->

### See Also

- [Growth Phases — User Guide: Monocarpic Plants](../user-guide/growth-phases.md#monokarpische-pflanzen)
- [Propagation Management — User Guide](../user-guide/propagation.md#automatische-kindel-fortfuehrung)
- [Database Schema — Plant Instance Graph](database-schema.md#plant-instance-graph)
- [Error Handling](../api/error-handling.md)

---

## Lifecycle Configuration: Derived Field `grown_as_annual`

Botanically perennial species that are cultivated in practice like annuals (the classic example: the tomato) get a derived, read-only flag in the lifecycle response. <!-- REQ-001 / REQ-003 -->

### Additional Field in the Lifecycle Response

```
GET /api/v1/species/{species_key}/lifecycle
```

`LifecycleResponse` additionally includes:

| Field | Type | Meaning |
|------|-----|----------|
| `grown_as_annual` | boolean | `true` when `cultivation_cycle_type == "annual"` while `cycle_type != "annual"` — i.e. the species is cultivated as an annual in practice even though it is not botanically annual. |

!!! note "Derived, not persisted, not a request field"
    `grown_as_annual` is a server-computed response field (`computed_field`): it is re-derived from `cycle_type` and `cultivation_cycle_type` on every request, is never independently stored in the database, and cannot be set via `POST`/`PUT` — a value sent in the request body is ignored.

### See Also

- [Growth Phases — User Guide: Botanical Life Cycle vs. Cultivation Cycle Type](../user-guide/growth-phases.md#botanischer-lebenszyklus-vs-anbau-zyklustyp)

---

## Requirement Profiles: Origin of the Light Duration (`photoperiod_source`)

A phase's requirement profile records where its light duration `photoperiod_hours` comes from. Only a sourced light duration says something about the plant; the tent hint compares only those. <!-- REQ-003, REQ-053 §9.2a, #2857 -->

| Value | Meaning |
|-------|---------|
| `sourced` | From a species profile in the seed data, or saved by a person through `POST`/`PUT /api/v1/profiles/requirements` |
| `generated` | Taken by the profile generator from its phase template, which is the same for every species (also `POST /api/v1/profiles/generate-defaults/{phase_key}`) |
| `default` | Nobody chose it: the template does not know the phase, the fallback of 18.0 h applies |
| `null` | Profile from before the field existed, origin unknown |

- `GET /api/v1/profiles/requirements/{phase_key}` returns the field.
- `POST /api/v1/profiles/requirements` and `PUT /api/v1/profiles/requirements/{key}` always set it to `sourced`. A `photoperiod_source` in the request body is ignored; a client cannot state another origin.
- Existing installations need no migration: at start-up the seed loaders write `sourced` into every profile whose light duration a species profile names. Other profiles keep their origin.

**Tent hint in `GET /api/v1/t/{slug}/locations/{key}/summary`.** `tent_hints[]` forms groups (`groups[]`) only from light durations with `sourced`. Plants with `generated`, `default`, `null` or without a profile count as unknown (`unknown_plant_count`, the first five in `unknown_plant_names`). Two groups at least one hour apart give `tent.photoperiod_conflict` (`warning`); otherwise at least two plants, at least one of them unknown, give `tent.photoperiod_unknown` (`info`). Plants in a young phase are not counted.

---

## Requirement Profiles: Phase Without a VPD Target or Without Watering

Two fields of a requirement profile may be empty (`null`). <!-- REQ-003, #3417 -->

| Field | `null` means |
|-------|--------------|
| `vpd_target_kpa` | The species profile states no VPD target for this phase, for example for a dormant tuber |
| `irrigation_frequency_days` | This phase is not watered, for example in dry storage |

- `GET /api/v1/profiles/requirements/{phase_key}` returns the empty field as `null`. Do not read it as `0`.
- `POST /api/v1/profiles/requirements` accepts `null`. If the field is missing from the request body, the default `1.0` applies.
- `PUT /api/v1/profiles/requirements/{key}` empties a field only when you send `null` explicitly. This works for `vpd_target_kpa`, `irrigation_frequency_days` and `co2_ppm`:

| Field | `null` sent | Field left out |
|-------|-------------|----------------|
| `vpd_target_kpa` | empty | `1.0` |
| `irrigation_frequency_days` | empty | `1.0` |
| `co2_ppm` | empty | stored value stays |

---

## Species: Language-Tagged Common Names (`common_names_i18n`)

Species also carry their common names grouped by language, so the matching name can later be picked per UI language. <!-- REQ-001 / UI-NFR-007 R-009a -->

### Fields

| Field | Type | Meaning |
|-------|------|---------|
| `common_names` | list[string] | Flat list of all names in all languages — basis for search, forms and CSV import. Unchanged. |
| `common_names_i18n` | object (language code → list[string]) | Names per language in preference order, the first name is the preferred one. Keys in use today: `de`, `en`. Default `{}`. |

```json
{
  "scientific_name": "Solanum lycopersicum",
  "common_names": ["Tomate", "Tomato"],
  "common_names_i18n": { "de": ["Tomate"], "en": ["Tomato"] }
}
```

### Rules

- Every name in `common_names_i18n` must also be in `common_names`. The map assigns existing names to a language and never introduces a name of its own. A request that violates this gets `422`; the name is never appended silently.
- Keys are lowercase language codes with 2–3 letters (`de`, `en`, `fil`); other keys give `422`.
- Names are stripped of surrounding whitespace, an empty name gives `422`. Duplicate names within one language are dropped, a language left without names is omitted.

### Writing

`POST /api/v1/species` and `PUT /api/v1/species/{key}` accept `common_names_i18n` as an optional field:

| Request | Effect |
|---------|--------|
| `POST` without the field | The species is created with `{}`. |
| `PUT` without the field | The stored map is kept. Names you remove from `common_names` in this `PUT` also disappear from the map. |
| `PUT` with `{}` | The map is cleared. |
| `PUT` with a map | The map is replaced by the one sent (rules above). |

### Reading

`GET /api/v1/species` (and the single-species read) returns `common_names_i18n`. The same field is part of the species summaries in plant instances (as `species_common_names_i18n` or `common_names_i18n` in the species object), planting runs, companion-planting compatibility and the species lists of phase sequences and phase definitions.

### Catalogue Data

The shipped global catalogue (213 species) carries German and English names derived from the plant fact sheets. Existing installations get them at start-up through the seed sync; no migration is needed. The sync only touches rows of the global catalogue; species owned by a tenant are never touched.

### Display Rule

The name shown is the one in the UI language, else the German one, else the scientific name. For a species without an assignment (`{}`, for example a species a tenant created or imported via CSV), it is the first entry of `common_names`. For a species with an assignment the first entry is not a valid basis, because the order of the list carries no language.

The web UI and the server follow the same rule. Fields in which the server returns a single display name follow the language of the request:

| Response | Field |
|----------|-------|
| `GET /api/v1/t/{slug}/care-reminders/dashboard` | `species_name` |
| `GET /api/v1/t/{slug}/dashboard/aggregated` (widget `plant_grid`) | `species_common_name` |
| `GET /api/v1/t/{slug}/calendar/sowing` | `common_name` |
| `GET /api/v1/t/{slug}/locations/{key}/plant-states` | `species_name` |
| `GET /api/v1/t/{slug}/locations/{key}/succession-recommendation` | `common_name` |
| `GET /api/v1/t/{slug}/overwintering-profiles/hardiness-overview` | `species_common_name` |
| `GET /api/v1/t/{slug}/tasks/workflows` and `…/workflows/{key}/executions` | `species_name` |
| `GET /api/v1/t/{slug}/diary` | `species_name` (only when the scientific name is missing) |

The language comes from the `Accept-Language` header, which the web UI sends with its active language on every request. The server evaluates it by weight (`q`) and supports `de` and `en`. Any other or a missing header yields `de`. The print endpoints use their `locale` parameter instead.

```bash
curl -H "Authorization: Bearer $TOKEN" -H "Accept-Language: en" \
  https://kamerplanter.example/api/v1/t/mein-garten/calendar/sowing
```

!!! note "Texts without a request stay German"
    What the server writes without a request is created in the canonical language German: reminders, notifications, summaries of the MCP tools and the names of automatically generated workflow templates. Stored names keep the language they were created in.

### See Also

- [Master Data: Plant Species — User Guide](../user-guide/plant-management.md)
- [Error Handling](../api/error-handling.md)

---

## Season & Overwintering Automation

These endpoints read the automatically computed season state of a site and the automatically materialised overwintering profile of a plant. Both are derived without user interaction as soon as a plant is assigned to a frost-exposed location — by default, a location on an outdoor, greenhouse, or balcony site (`OVERWINTERING_SITE_TYPES`), or a location with a manual frost-exposure override on a site of another type (see [Setting Frost Exposure for a Location](../user-guide/locations-substrates.md#setting-frost-exposure-for-a-location)) — on plant creation, on a site change, and additionally as a safety net from the daily season evaluation run — see [Season Automation](../user-guide/season-automation.md) and [Overwintering](../user-guide/overwintering.md) in the user guide. <!-- REQ-047 -->

All endpoints are under the tenant-scoped path `/api/v1/t/{tenant_slug}/` and require a valid JWT token.

### Read a Site's Season State

```
GET /api/v1/t/{tenant_slug}/sites/{site_key}/season-state
```

**Response (200):**

```json
{
  "site_key": "sites/12",
  "season_state_id": "season-4f2a9c1b3d0e",
  "phase": "pre_winter",
  "trigger_tier": "live",
  "trigger_reason_i18n_key": "pages.season.trigger.frostForecast",
  "season_year": 2026,
  "entered_phase_at": "2026-10-18T06:30:00Z",
  "last_min_temp_c": 3.5,
  "forecast_first_frost_date": "2026-10-24",
  "estimated_first_frost_md": "10-20",
  "estimated_last_frost_md": "04-15",
  "evaluated_at": "2026-10-19T06:30:00Z"
}
```

`phase` ∈ `growing`, `pre_winter`, `winter_dormancy`, `pre_spring`. `trigger_tier` ∈ `live`, `climatological`, `calendar` — which cascade tier (see [Season Automation](../user-guide/season-automation.md#where-the-assessment-comes-from-the-three-data-sources)) currently determines the state.

If no season state exists yet for the site, the endpoint evaluates it lazily and persists the result instead of returning `404`.

**Error Codes:**

| HTTP Status | Meaning |
|-------------|---------|
| `404` | Site not found or does not belong to the tenant |
| `409` | Site has no frost exposure: neither is its type `outdoor`, `greenhouse`, or `balcony`, nor is at least one of its locations manually marked frost-exposed — only frost-exposed sites run a season state |

### Season Overview Across All Sites

```
GET /api/v1/t/{tenant_slug}/season/overview
```

Returns `{"states": [ ... ]}` with one `SeasonStateResponse` object (see above) per frost-exposed site of the tenant — that is, sites of type outdoor, greenhouse, or balcony, plus sites of other types with at least one location manually marked frost-exposed. Feeds the "Winter Protection" dashboard widget (see [Personalizing the Dashboard](../user-guide/dashboard-personalization.md)).

### Read a Plant's Overwintering Profile

```
GET /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering
```

**Response (200):** the `OverwinteringProfile` object, including `auto_generated`, `user_overridden`, `derived_path` (`A` = in-situ, `B` = relocated) and `materialized_at`.

**Error Codes:** `404` if the plant has no (materialised) profile — e.g. because it is winter-hardy, is not at a frost-exposed site, or has not yet transitioned into "winter approaching".

### Read a Plant's Overwintering Status

```
GET /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering/status
```

Additive, read-only companion to `GET .../overwintering`: always returns `200`, even without a profile at all — useful for the plant detail page to distinguish "winter-hardy", "protection needed, plan pending", and "site not frost-exposed" without abusing the profile endpoint's 404 case for that.

**Response (200):** `PlantOverwinteringStatus` object:

```json
{
  "has_profile": false,
  "hardiness_light": "yellow",
  "will_materialize": true,
  "site_overwinterable": true
}
```

| Field | Meaning |
|-------|---------|
| `has_profile` | Whether an overwintering profile is already materialised. |
| `hardiness_light` | Winter-hardiness rating (`green`, `yellow`, `red`), or `null` if it cannot be determined (e.g. missing species or site assignment). |
| `will_materialize` | Whether a profile is (still) auto-created — `true` only when `site_overwinterable` is true and the rating is not `green`. |
| `site_overwinterable` | Whether the site type is frost-exposed at all (`outdoor`, `greenhouse`, `balcony`). `false` for indoor, windowsill, grow-tent, or an unresolvable site. |

**Error Codes:** none — the endpoint always responds with `200`, even for a foreign or unresolvable plant (protects against a cross-tenant existence oracle via the 404 difference).

### Override an Overwintering Profile

```
PATCH /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering
```

Sets individual fields of the profile and marks it `user_overridden: true`. From then on the automation only fills in missing fields, without overwriting values you've already set.

**Error Codes:**

| HTTP Status | Meaning |
|-------------|---------|
| `404` | Plant or profile not found, or does not belong to the tenant |
| `422` | Invalid value, or the chosen protection measure contradicts the winter-hardiness rating (D5 invariant — e.g. "dig up & store" on a winter-hardy rating) |

### Reset an Overwintering Profile to Automatic

```
POST /api/v1/t/{tenant_slug}/plants/{plant_key}/overwintering/reset
```

Resets `user_overridden` to `false` and re-materialises the profile fully from the species profile and the site's winter-hardiness rating.

**Error Codes:** `404` if the plant or profile is not found or does not belong to the tenant.

### See Also

- [Season Automation — User Guide](../user-guide/season-automation.md)
- [Overwintering — User Guide](../user-guide/overwintering.md)
- [Environment Variables — Season & Overwintering Automation](environment-variables.md#season-overwintering-automation)
- [Error Handling](../api/error-handling.md)

---

## Plant Identification: Reference Image Contribution (Self-Hosted Recognition)

When creating a plant from a photo identification, a user can optionally contribute the identification photo as a training reference for the self-hosted DINOv2 recognition (see [Assigning the Photo to the New Plant — User Guide](../user-guide/plant-identification.md#assigning-the-photo-to-the-new-plant)). <!-- Issue #447 -->

```
POST /api/v1/t/{tenant_slug}/identification/reference
```

Requires a valid JWT token and at least the tenant role **grower**. Only available when self-hosted DINOv2 recognition is active (`INFERENCE_SERVICE_ENABLED=true`) — the external Pl@ntNet path has no local reference index.

**Request Body:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|--------------|
| `image` | file | Yes | JPEG or PNG image, maximum `IDENTIFICATION_MAX_IMAGE_SIZE_MB` |
| `species_key` | string | Yes | Resolved species key the reference image is attached to |

!!! note "No `scientific_name` field"
    The endpoint does **not** expect a `scientific_name` form field. The scientific name is derived server-side from the `species_key` record; any value sent alongside it is ignored.

**Response (202 Accepted):** `ReferenceContributionResponse`

```json
{
  "accepted": true,
  "pending_review": true,
  "species_key": "species/123",
  "dim": 768
}
```

| Field | Type | Meaning |
|-------|------|---------|
| `accepted` | boolean | Whether the contribution was accepted and indexed |
| `pending_review` | boolean | `true` while the contribution is **quarantined** (`is_active=false`) and does not yet affect other users' active recognition. Becomes `false` only after a platform admin approves it. |
| `species_key` | string | The species key the reference image was attached to |
| `dim` | integer \| null | Dimensionality of the computed embedding vector |

**Error Codes:**

| HTTP Status | Meaning |
|-------------|---------|
| `403` | Active tenant role below **grower** (e.g. **viewer**) |
| `403` | The `reference_contribution` consent is missing or was revoked (`CONSENT_REQUIRED`) |
| `404` | `species_key` does not reference a known species |
| `409` | Self-hosted recognition is not enabled (`INFERENCE_SERVICE_ENABLED=false`) |
| `409` | Contributions are disabled in Light mode (REQ-034 §4.1) |
| `413` | Image exceeds `IDENTIFICATION_MAX_IMAGE_SIZE_MB` |
| `415` | `Content-Type` is neither `image/jpeg` nor `image/png` |
| `422` | Image cannot be decoded (corrupt or not a valid image format) |
| `429` | Daily contribution quota (`REFERENCE_CONTRIBUTION_RATE_LIMIT_PER_USER_DAY`) exhausted |

!!! note "Security model (quarantine, provenance, dedup)"
    Every contribution is stored with `source="user_contributed"`, `is_active=false`, and the contributing user and tenant as provenance — it therefore does not affect other tenants' recognition until a platform admin has reviewed it. The dedup key (`source_record_id`) is derived from the tenant, the contributing user, and the SHA-256 hash of the normalized image: re-submitting the same photo updates your own row instead of creating another one. If a different person contributes the same image — even across tenants — they get their own row as of issue #1770; before that, a plain image hash as the key made such a contribution land on the first contributor's row, so that person's erasure also removed the other person's contribution, and the second person's own erasure never reached it. The original image itself is never persisted — only the embedding.

### See Also

- [Identify a Plant by Photo — User Guide: Assigning the Photo to the New Plant](../user-guide/plant-identification.md#assigning-the-photo-to-the-new-plant)
- [Curating Reference Images — User Guide](../user-guide/reference-image-curation.md)
- [Environment Variables — Photo Identification](environment-variables.md#photo-identification-req-029)
- [Error Handling](../api/error-handling.md)

---

## Dashboards <!-- REQ-045 --> {#dashboards}

Every member has their own dashboards in every tenant. A dashboard consists of views, and each view has its own layout. There is no minimum role; Viewers write their own as well. API keys are refused with `403`.

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/v1/t/{slug}/dashboards` | Your dashboards in this tenant |
| `GET` | `/api/v1/t/{slug}/dashboards/{key}` | One of them |
| `PATCH` | `/api/v1/t/{slug}/dashboards/{key}/views/{view_id}` | Write the layout of a view |
| `POST` | `/api/v1/t/{slug}/dashboards` | Create or duplicate a dashboard (`201`) |
| `PATCH` | `/api/v1/t/{slug}/dashboards/{key}` | Rename it, make it the default, name and order its views |
| `PUT` | `/api/v1/t/{slug}/dashboards/order` | Order the dashboards |
| `POST` | `/api/v1/t/{slug}/dashboards/{key}/reset` | Set the first view to the base selection and delete the others |
| `DELETE` | `/api/v1/t/{slug}/dashboards/{key}` | Delete a dashboard (`204`) |
| `POST` | `/api/v1/t/{slug}/dashboards/{key}/views` | Create or duplicate a view (`201`) |
| `DELETE` | `/api/v1/t/{slug}/dashboards/{key}/views/{view_id}` | Delete a view |

As long as you have not saved anything, the server returns a derived first dashboard: with your former `dashboard_layout` from the preferences, or with `layout: null` if you never personalized anything (the base selection of your experience level then applies). Only your first change creates it, including the creation of a second dashboard; the `key` stays the same.

```json title="PATCH …/views/view-1"
{
  "base_revision": 0,
  "layout": {
    "schema_version": 2,
    "widgets": [
      {"instance_id": "w-1", "widget_key": "harvest_forecast", "config": {"timeframe_days": 30}}
    ],
    "placements": {"lg": [{"instance_id": "w-1", "x": 0, "y": 0, "w": 4, "h": 4}]}
  }
}
```

`base_revision` is the `revision` of the view your change is based on. `layout: null` restores the base selection. The response is the whole dashboard with the new revision.

### Reads for the care widgets {#dashboard-widget-reads}

Every widget loads its own data, with its settings as parameters. Every member may read. <!-- REQ-009 §1.8 -->

| Method | Path | Parameters |
|--------|------|------------|
| `GET` | `/api/v1/t/{slug}/dashboard/tasks-due` | `location_key`, `limit` (1–20, default 5), `include_overdue` (default `true`) |
| `GET` | `/api/v1/t/{slug}/dashboard/plants-overview` | `group_by`: `phase` (default) or `location` |
| `GET` | `/api/v1/t/{slug}/tanks/overview` | `only_conspicuous` (default `false`), `limit` (1–50, default 10) |
| `GET` | `/api/v1/t/{slug}/care-reminders/dashboard` | `location_key`, `reminder_type` (repeatable), `range_days` (0–7) |

- `location_key` includes the areas below it. If the location no longer exists, the answer is `404`.
- `tasks-due` contains neither care tasks nor blocked ones; `has_more` says whether there are more than `limit`. For a planned watering (`is_planned_watering`) `name` is a technical key; `planned_run` and `planned_channel` name the run and the channel. If a run stands at several locations, `location_name` lists them and `location_key` is `null`.
- `tanks/overview` names per tank the latest fill level in percent and in litres, each with a time of its own, `is_low` and the most pressing maintenance step (`next_step`). `total` counts the matching tanks, `tanks_total` all of them.
- Maintenance never performed has the status `never_performed` there and in `…/tanks/maintenance/due`; `next_due` and `days_until` are `null` then.
- `care-reminders/dashboard` without parameters answers as before. New fields per entry: `location_key`, `location_name`, `photo_uri`, `rain_deferred`, `task_key` and `occurrence`.
- `POST /api/v1/care-reminders/plants/{plant_key}/confirm` and `…/snooze` accept this `occurrence`. If the reminder was answered in the meantime, the answer is `409` with the code `care_reminder.already_answered`, and nothing is recorded twice.

### Managing Dashboards and Views

A tenant holds at most 10 of your dashboards, and a dashboard at most 10 views. Names have 1 to 60 characters and may repeat; `null` means "not named".

```json title="POST …/dashboards"
{
  "name": "Greenhouse",
  "views": [{"name": "Overview", "layout": null}]
}
```

- **Create:** you send the views with their layouts. `layout: null` is the base selection of your experience level, a layout without widgets an empty view. For a copy, send `copy_of` with the `key` instead of `views`. A view works the same way with `layout` or `copy_of` (the `view_id`).
- **`replace_untouched: true`** replaces your only dashboard if you never changed it. The user interface uses it when it takes over dashboards from Light Mode.
- **Change (`PATCH`):** only the fields you send are changed. `is_default: true` makes the dashboard the default. `views` names all views with `view_id` and `name` in the new order.
- **Order:** `{"keys": [...]}` names all your dashboards in the new order.
- **Delete:** if it was the default dashboard, the first remaining one becomes the default.

| Status | Meaning |
|--------|---------|
| `403` | Called with an API key, or not a member of the tenant |
| `404` | The dashboard or view does not exist for you in this tenant |
| `409` `DASHBOARD_REVISION_CONFLICT` | The view was changed in the meantime; nothing was written. Read again and decide |
| `409` `DASHBOARD_STRUCTURE_CONFLICT` | Your list does not name exactly the stored dashboards or views. Read again |
| `422` `DASHBOARD_LIMIT_REACHED`, `DASHBOARD_VIEW_LIMIT_REACHED` | There are 10 dashboards or 10 views already |
| `422` `LAST_DASHBOARD`, `LAST_DASHBOARD_VIEW` | The last dashboard and the last view can only be reset |
| `422` | Invalid setting of a known widget, or a layout that is too large. An unknown widget is not an error, it is kept |

!!! note "The `dashboard_layout` field of the preferences"
    `GET`/`PATCH /api/v1/t/{slug}/user-preferences` still knows `dashboard_layout` for older clients. The user interface no longer writes it. After your first save in a tenant, a change to this field no longer has an effect there.

### See Also

- [Personalizing the Dashboard — User Guide](../user-guide/dashboard-personalization.md)
- [Error Handling](../api/error-handling.md)

---

## AI Assistant <!-- REQ-031 --> {#ki-assistent}

!!! note "Partially available"
    The endpoints documented here are implemented and active. Of the full specification scope (including background tip-card generation, a tenant-settings endpoint, and provider management via API), only the endpoints listed below have been implemented so far — see the notes in each section.

Every endpoint responds with `404 Not Found` when the platform operator has disabled AI features instance-wide (`AI_FEATURES_ENABLED=false`) — the AI API then effectively doesn't exist. Details on the three-stage toggle: [AI Assistant — User Guide](../user-guide/ai-assistant.md#how-the-ai-assistant-is-structured-three-stage-toggle).

### Knowledge question in Light Mode

!!! warning "Light Mode only"
    `/api/v1/public/ai/ask` and `/api/v1/public/ai/health` exist only with `KAMERPLANTER_MODE=light`. In full mode both paths answer `404`; the knowledge question there is `POST /api/v1/t/{tenant_slug}/ai/knowledge/ask` (see [Tenant-scoped endpoints](#tenant-scoped-endpoints)).

The routes require a signed-in principal (`get_current_user`); in Light Mode that is always the system user without a login, so the Light Mode UI needs no sign-in. IP rate-limited (`AI_PUBLIC_RATE_LIMIT_PER_MIN`, default 10/minute). **No** tenant or plant context is passed to the knowledge base.

```
POST /api/v1/public/ai/ask
```

**Request Body:**

| Field | Type | Required | Description |
|-------|------|----------|--------------|
| `question` | string | Yes | 3–2000 characters |
| `language` | `de` \| `en` | No | Default: `de` |

**Response (200):** `AiResponseSchema`

```json
{
  "answer_text": "VPD (vapor pressure deficit) describes the difference ...",
  "sources": [
    { "source_key": "vpd-basics", "source_type": "guide", "title": "VPD basics", "score": 0.87, "language": "de" }
  ],
  "language": "de",
  "language_mismatch_warning": false,
  "uses_tenant_data": false,
  "uses_cloud_provider": false,
  "confidence": "high",
  "fallback_species": null,
  "cultivar_hint": null,
  "model_name": "gemma3:12b",
  "provider_type": "ollama",
  "kb_version": "ks-1.4.2-idx-20260420",
  "generated_at": "2026-07-11T10:15:00Z"
}
```

`confidence` is one of `high` | `medium` | `low` | `none` (ADR-002 — drops when the question references a tenant-owned species/cultivar that isn't in the knowledge base).

```
GET /api/v1/public/ai/health
```

**Response (200):** `{ "healthy": true }`

### Tenant-scoped endpoints

The following endpoints live under `/api/v1/t/{tenant_slug}/ai/` and require a valid JWT token plus an active tenant membership. Reads (`GET`) and creating or deleting one's own conversations are open to every member; refreshing, dismissing or marking tips as acted on, `/explain` and sending a message require at least the grower role (`grower`).

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/ai/tips?context_type=&context_key=&language=` | Tip cards for a context (cache-first) |
| `POST` | `/ai/tips/refresh?context_type=&context_key=&language=` | Force-regenerate tip cards (cache miss) |
| `POST` | `/ai/tips/{tip_key}/dismiss` | Dismiss a tip |
| `POST` | `/ai/tips/{tip_key}/acted-on` | Mark a tip as acted on |
| `GET` | `/ai/daily-tip?language=` | A single tip of the day (may be `null`) |
| `POST` | `/ai/daily-tip/dismiss` | Dismiss today's daily tip |
| `POST` | `/ai/explain` | "Why?" explanation for a concrete item |
| `GET` | `/ai/conversations` | List conversations |
| `POST` | `/ai/conversations` | Start a new conversation |
| `POST` | `/ai/conversations/{conversation_key}/messages` | Send a message — answer streams back as SSE |
| `DELETE` | `/ai/conversations/{conversation_key}` | Delete a conversation immediately (GDPR Art. 17) |
| `GET` | `/ai/providers` | List available providers (read-only) |
| `POST` | `/ai/knowledge/ask` | Free-form knowledge question (grower and up); consent `ai_knowledge_question`, with plant values in `context` also `ai_tenant_data_access`. Response `{ answer, question_type, model, usage, sources[], provider_type, uses_cloud_provider }` — the cloud label comes from the platform's system default provider, because the Knowledge Service answers with its own model. When that model is a cloud model, the route additionally requires `ai_cloud_processing` and the garden's `ai_allow_cloud_providers` (otherwise `403 AI_DISABLED_FOR_TENANT`); the garden's own provider does not count here |

!!! info "API only / operator configuration: enabling for a tenant"
    Every one of these endpoints additionally requires `tenant.settings.ai_features_enabled=true` — there is currently neither a UI nor a dedicated `GET`/`PUT` endpoint for this; the field can only be set directly on the tenant document. Without this, every tenant-scoped endpoint responds with `403` and `{ "detail": "ai.disabled_for_tenant" }` (error code `AI_DISABLED_FOR_TENANT`).

`POST /ai/explain` expects the following request body:

| Field | Type | Description |
|-------|------|-------------|
| `subject_type` | `task` \| `reminder` \| `phase_transition` \| `feeding_event` | Type of the item to explain |
| `subject_key` | string | Key of the item |
| `question_template_id` | string | ID of the curated question template |
| `language` | `de` \| `en` | Optional, default: `de` |

`POST /ai/conversations/{conversation_key}/messages` returns the answer as `text/event-stream` (SSE) with the event types `token` (a single answer token), `done` (the final `AiResponseSchema` as JSON), and `error`.

**Error Codes (all tenant-scoped endpoints):**

| HTTP Status | Error Code | Meaning |
|-------------|-----------|---------|
| `404` | — | AI features disabled instance-wide (stage 1) |
| `403` | `AI_DISABLED_FOR_TENANT` | AI features disabled for this tenant (stage 2) |
| `403` | `CONSENT_REQUIRED` | Required consent missing (stage 3; the missing purpose is named machine-readably in `details[0].purpose`: `ai_knowledge_question`, `ai_tenant_data_access` or `ai_cloud_processing`) |

### Global endpoints (platform admin)

```
GET /api/v1/ai/knowledge-service/health
```

Requires platform admin rights. Only mounted in full mode (`KAMERPLANTER_MODE=full`). Returns `{ "healthy": true|false }`.

### See Also

- [AI Assistant — User Guide](../user-guide/ai-assistant.md)
- [Privacy & GDPR — User Guide](../user-guide/privacy.md)
- [Environment Variables — AI Assistant](environment-variables.md#ki-assistent)
- [Error Handling](../api/error-handling.md)

---

## CV Disease Diagnosis <!-- REQ-038 -->

Photo-based **condition diagnosis** (disease, nutrient deficiency, and — as a secondary category — pest) from a leaf photo, distinct from species identification ([Plant Identification](#plant-identification-reference-image-contribution-self-hosted-recognition)) and from the dedicated [Pest Detection](../user-guide/pest-detection.md): this diagnosis answers "what is wrong with the plant?", not "which species/pest is this?". Recognition runs self-hosted in the inference service; the uploaded photo is stripped of EXIF metadata server-side and is **never persisted** — only a SHA-256 fingerprint is kept (`image_deleted_at` is set on every response).

All endpoints live under the tenant-scoped path `/api/v1/t/{tenant_slug}/cv-diagnosis/` and require a valid JWT token. Read endpoints (`/status`, `/history`) need no special tenant role; write endpoints (`/diagnose`, `/diagnose/{request_key}/confirm`) require at least the **grower** role.

!!! danger "Always a hypothesis — never an automatic treatment"
    Every response carries a never-empty `disclaimer` field. A CV diagnosis **never** automatically triggers a treatment and does **not** bypass any pre-harvest interval gate (see [Integrated Pest Management (IPM)](../user-guide/pest-management.md)) — `POST .../confirm` creates at most an IPM inspection **suggestion** that you review and confirm yourself.

### Check Availability

```
GET /api/v1/t/{tenant_slug}/cv-diagnosis/status
```

**Response (200):** `CvDiagnosisStatusResponse`

```json
{
  "available": false,
  "feature_enabled": false,
  "adapter_key": "local_cv_diagnosis",
  "phenotype_available": false,
  "class_count": 0
}
```

| Field | Type | Meaning |
|------|-----|----------|
| `available` | boolean | Whether the feature can be used (`feature_enabled` **and** a loaded classifier model). Drives whether a future photo-diagnosis button is shown in the frontend. |
| `feature_enabled` | boolean | Operator switch (`CV_DIAGNOSIS_ENABLED`), independent of whether a model is already loaded. |
| `adapter_key` | string | Identifier of the active adapter. Currently only `local_cv_diagnosis` (self-hosted, no image data leaves the instance). |
| `phenotype_available` | boolean | Whether the PlantCV phenotype pipeline is available in the inference service. |
| `class_count` | integer | Number of disease/deficiency/pest classes supported by the loaded classifier. |

### Run a Photo Diagnosis

```
POST /api/v1/t/{tenant_slug}/cv-diagnosis/diagnose
```

Requires at least the tenant role **grower** — the **viewer** role receives `403`. Consent `plant_diagnosis` is required in **Full mode** and is enforced server-side (`403 CONSENT_REQUIRED` without a granted consent); in [Light mode](../user-guide/light-mode.md) the server-side check is skipped, since no consent subsystem exists there (see [Privacy & GDPR](../user-guide/privacy.md)).

**Request Body:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|--------------|
| `image` | file | Yes | JPEG or PNG image, maximum `CV_DIAGNOSIS_MAX_IMAGE_SIZE_MB` (default 5 MB) |
| `plant_key` | string | No | Plant instance the diagnosis is attached to |

**Query Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `phenotype` | boolean | `false` | Also compute PlantCV phenotype metrics (leaf area, green index, discolored/necrotic area ratio) — only effective when `phenotype_available == true` |

**Response (200):** `CvDiagnosisResponse`

```json
{
  "key": "plant_diagnosis_requests/abc123",
  "plant_instance_key": "plant_instances/101",
  "inspection_key": null,
  "classifications": [
    {
      "label": "septoria_leaf_spot",
      "category": "disease",
      "scientific_name": null,
      "probability": 0.74,
      "highlight": false,
      "matched_disease_key": "diseases/septoria",
      "matched_pest_key": null,
      "matched_symptom_slug": null
    }
  ],
  "phenotype": null,
  "model_meta": {
    "model_name": "kamerplanter-leaf-disease-v1",
    "training_base": "imagenet-dinov2-backbone",
    "fine_tuned_on": ["plantdoc-ccby4"],
    "onnx_checksum": "sha256:...",
    "model_version": "20260601",
    "class_count": 17
  },
  "adapter_key": "local_cv_diagnosis",
  "is_confident": false,
  "disclaimer": "Only a hypothesis of the image recognition — not a confirmed diagnosis. Please verify professionally before treating; get a second opinion if unsure.",
  "confirmed_labels": [],
  "image_hash": "sha256:9f86d0...",
  "image_deleted_at": "2026-07-11T14:30:02Z",
  "created_at": "2026-07-11T14:30:00Z"
}
```

| Field | Meaning |
|------|----------|
| `classifications[].category` | `disease`, `deficiency`, `pest`, or `healthy` (no abnormality detected) |
| `classifications[].probability` | Confidence 0.0–1.0. Hits below the display floor (`CV_CLASSIFIER_CONFIDENCE_SHOW`) are dropped and never appear in the list. |
| `classifications[].highlight` | `true` at or above the highlight threshold (`CV_CLASSIFIER_CONFIDENCE_HIGHLIGHT`) — a UI emphasis hint only, **never** an auto-accept |
| `classifications[].matched_disease_key` / `matched_pest_key` | Key matched against the IPM stammdaten ([Integrated Pest Management](../user-guide/pest-management.md)), only set for `category` `disease` or `pest` |
| `classifications[].matched_symptom_slug` | Only set for `category == "deficiency"` — REQ-010 has no dedicated deficiency stammdaten collection (yet), so matching runs via symptom slugs instead |
| `is_confident` | `true` when at least one actionable hit (`disease`/`deficiency`/`pest`) is highlighted. Does **not** mean "confirmed" — it's a UI classification only |
| `model_meta` | Model card / provenance: `fine_tuned_on` lists the training source (`plantdoc-ccby4` — CC BY 4.0; **PlantVillage is not used**, see [License Notices](#license-notices-req-038)) |
| `image_hash` / `image_deleted_at` | Evidence that **no** original image is stored — only the fingerprint is retained |

**Error Codes:**

| HTTP Status | Meaning |
|-------------|---------|
| `403` | Active tenant role below **grower**, or consent `plant_diagnosis` missing (Full mode) |
| `413` | Image exceeds `CV_DIAGNOSIS_MAX_IMAGE_SIZE_MB` or the internal decompression-bomb pixel limit |
| `415` | `Content-Type` is neither `image/jpeg` nor `image/png` |
| `422` | Image cannot be decoded (corrupt or not a valid image format) |
| `503` | The self-hosted classifier is not enabled or not reachable (`CV_DIAGNOSIS_ENABLED=false` or no loaded model) |

### Confirm a Diagnosis into an IPM Inspection Suggestion

```
POST /api/v1/t/{tenant_slug}/cv-diagnosis/diagnose/{request_key}/confirm
```

Requires at least the tenant role **grower**. Creates an [IPM inspection](../user-guide/pest-management.md) as a **suggestion** from the confirmed classes — **never** an automatic treatment; the pre-harvest interval gate always stays active.

**Request Body:**

```json
{
  "plant_key": "plant_instances/101",
  "confirmed_labels": ["septoria_leaf_spot"]
}
```

| Field | Type | Required | Description |
|-------|------|----------|--------------|
| `plant_key` | string | Yes | Plant instance the created inspection is attached to |
| `confirmed_labels` | list[string] | No | Class labels to confirm; defaults to the highlighted (`highlight == true`) classes when omitted |

**Response (201):** `ConfirmDiagnosisResponse`

```json
{
  "inspection_key": "inspections/42",
  "detected_disease_keys": ["diseases/septoria"],
  "detected_pest_keys": [],
  "confirmed_labels": ["septoria_leaf_spot"]
}
```

**Error Codes:**

| HTTP Status | Meaning |
|-------------|---------|
| `403` | Active tenant role below **grower** |
| `404` | `request_key` unknown or does not belong to the tenant (cross-tenant access fails indistinguishably — no existence oracle) |

### Retrieve Diagnosis History

```
GET /api/v1/t/{tenant_slug}/cv-diagnosis/history
```

**Query Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `limit` | integer | `20` | Maximum number of entries (1–100) |

**Response (200):** List of `CvDiagnosisResponse` (see above), sorted by creation date descending, scoped to the signed-in user's own diagnoses within the current tenant.

### License Notices {#license-notices-req-038}

The classifier is fine-tuned on the **PlantDoc** dataset (CC BY 4.0, attribution required) plus curated own-data field images; the phenotype pipeline uses **PlantCV** (MPL-2.0, used unmodified as a library). **PlantVillage is not used** (license unclear). Full attribution text: [`NOTICE.md`](https://github.com/nolte/kamerplanter/blob/main/NOTICE.md#cv-disease-diagnosis-req-038).

### See Also

- [My Plant Looks Sick — Symptom Diagnosis](../user-guide/plant-health-troubleshooting.md)
- [Pest Detection by Photo](../user-guide/pest-detection.md)
- [Integrated Pest Management (IPM)](../user-guide/pest-management.md)
- [Privacy & GDPR — AI Disease Diagnosis](../user-guide/privacy.md#ai-disease-diagnosis-plant_diagnosis)
- [Environment Variables — CV Disease Diagnosis](environment-variables.md#cv-disease-diagnosis-req-038)

---

## Aquaponics <!-- REQ-026 -->

Aquaponics introduces fish-plant closed-loop systems: fish stock, water tests with automatically calculated free ammonia, biofilter cycling detection, feeding, and nutrient supplementation. The frontend currently covers only part of the API (creating/listing systems, recording a water test, reading cycling progress and water quality) — see [Aquaponics — User Guide: For Technical Users / Self-Hosters](../user-guide/aquaponics.md#for-technical-users-self-hosters) for the full, still UI-less remainder of the API.

**Tenant-scoped** under `/api/v1/t/{tenant_slug}/aquaponics/` (28 endpoints, write calls require at least the **grower** role, deleting a system requires **admin**):

| Resource Group | Endpoints (Selection) |
|-----------------|------------------------|
| Systems | `GET`/`POST /systems`, `GET`/`PATCH`/`DELETE /systems/{key}`, `POST /systems/{key}/cycling-status` |
| Fish stock | `GET`/`POST /systems/{key}/fish-stocks`, `PATCH`/`DELETE /systems/{key}/fish-stocks/{stock_key}`, `POST .../mortality`, `GET .../biomass-history`, `GET .../mortality-rate` |
| Water tests & nitrogen cycle | `GET`/`POST /systems/{key}/water-tests`, `GET /systems/{key}/water-quality-status`, `GET /systems/{key}/nitrogen-cycle-chart`, `GET /systems/{key}/cycling-progress` |
| Feeding | `GET`/`POST /systems/{key}/feeding-events`, `GET /systems/{key}/feeding-recommendation`, `GET /systems/{key}/fcr-analysis` |
| Supplementation & deficiencies | `GET`/`POST /systems/{key}/supplementation`, `GET /systems/{key}/deficiency-check` |
| Safety & health | `GET /systems/{key}/safety-status`, `GET /systems/{key}/alerts`, `GET /systems/{key}/fish-health` |

**Global** (not tenant-scoped, no write access needed) under `/api/v1/fish-species/`:

| Endpoint | Description |
|----------|-------------|
| `GET /fish-species` | All 8 seed fish species with temperature zones and species-specific limits |
| `GET /fish-species/by-temperature-zone/{zone}` | Fish species filtered by temperature zone (`coldwater`, `temperate`, `warmwater`) |
| `GET /fish-species/{species_key}` | A single fish species |
| `GET /fish-species/{species_key}/compatible-plants` | Fish-plant compatibility via graph edges (temperature and nutrient match) |

### See Also

- [Aquaponics — User Guide](../user-guide/aquaponics.md)
- [Tank Management — User Guide](../user-guide/tanks.md)
- [Error Handling](../api/error-handling.md)

---

## Post-Harvest

All endpoints live under the tenant-scoped path `/api/v1/t/{tenant_slug}/post-harvest/` and require a valid JWT token. Read endpoints accept any active membership; write endpoints require at least the **grower** role; deleting a batch is **admin**-only. <!-- REQ-008 -->

| Method & Path | Description | Minimum role |
|---------------|-------------|--------------|
| `GET /post-harvest` | List the tenant's batches (optionally filtered by `harvest_batch`) | any membership |
| `POST /post-harvest/start-drying` | Take a harvest batch into post-harvest processing (stage "drying") | grower |
| `GET /post-harvest/{key}` | Batch details incl. the latest drying measurement and open mold-alert count | any membership |
| `POST /post-harvest/{key}/advance` | Advance the batch to the next stage (forward, one step) | grower |
| `POST /post-harvest/{key}/drying-progress` | Record a weight measurement (optionally also water activity, CO₂, snap-test result) | grower |
| `GET /post-harvest/{key}/drying-progress` | List all drying measurements of the batch | any membership |
| `POST /post-harvest/{key}/observations` | Record an environmental observation (may auto-raise a mold alert) | grower |
| `GET /post-harvest/{key}/observations` | List all environmental observations of the batch | any membership |
| `GET /post-harvest/{key}/mold-alerts` | List the batch's mold alerts | any membership |
| `DELETE /post-harvest/{key}` | Delete a batch | admin |

**Stage state machine:** `drying → curing → stored → released` — forward only, one step per call. The `drying → curing` transition additionally requires `dryness_progress_percent >= 95`.

**Error codes:**

| HTTP status | Meaning |
|-------------|---------|
| `403` | Active tenant role below the required minimum role |
| `404` | Batch not found or does not belong to the tenant |
| `422` | Invalid stage transition (backward, skip, or drying progress < 95% on `drying → curing`), or `current_weight_g` exceeds the batch's start weight |

### Example — Start drying

```bash
curl -X POST \
  "https://api.example.com/api/v1/t/mein-garten/post-harvest/start-drying" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "harvest_batch_key": "harvest_batches/42",
    "species_type": "flower",
    "drying_method": "hang_dry",
    "target_moisture_percent": 10
  }'
```

### See Also

- [Post-Harvest — User Guide](../user-guide/post-harvest.md)
- [Harvest — User Guide](../user-guide/harvest.md)
- [Error Handling](../api/error-handling.md)

---

## Environment Control & Actuators <!-- REQ-018 --> {#environment-control-actuators}

All endpoints live under the tenant-scoped path `/api/v1/t/{tenant_slug}/` and require a valid JWT token. Read calls accept any active membership; write calls (create, command, override, rules, schedules, emergency stop) require at least the **grower** role; deleting an actuator requires **admin**. The UI currently covers only part of the API (creating/listing/deleting an actuator, direct on/off command, emergency stop with the `fire_alarm` scenario) — see [Environment Control & Actuators — User Guide: For Technical Users / Self-Hosters](../user-guide/actuator-control.md#for-technical-users-self-hosters) for the full, still UI-less remainder of the API (schedules, rules, phase-linked profiles, envelope configuration).

| Resource group | Endpoints (selection) |
|-----------------|------------------------|
| Actuators | `GET`/`POST /locations/{location_key}/actuators`, `GET /actuators`, `GET`/`PUT`/`DELETE /actuators/{key}` |
| Command & override | `POST /actuators/{key}/command`, `POST`/`DELETE /actuators/{key}/override`, `GET /actuators/{key}/state` |
| Schedules | `GET`/`POST /actuators/{key}/schedules`, `PUT`/`DELETE /actuators/{key}/schedules/{schedule_key}`, `POST .../toggle` |
| Rules | `GET`/`POST /actuators/{key}/rules`, `GET /rules`, `PUT`/`DELETE /actuators/{key}/rules/{rule_key}`, `POST .../toggle`, `POST /rules/{rule_key}/test` |
| Control log | `GET /actuators/{key}/events`, `GET /actuators/{key}/events/stats`, `GET /locations/{location_key}/control-events`, `GET /locations/{location_key}/control-status`, `GET /locations/{location_key}/energy` |
| Phase-linked profiles | `GET`/`POST /phase-control-profiles`, `GET`/`PUT`/`DELETE /phase-control-profiles/{key}`, `POST .../apply`, see [Phase-Linked Profiles](#phasengebundene-profile) |
| Emergency stop | `GET`/`POST /emergency-stop`, `POST /emergency-stop/lift` |

### Phase-Linked Profiles {#phasengebundene-profile}

A control profile names a species and a phase and takes its targets from the [garden's phase targets](#eigene-phasenziele). <!-- REQ-018 §2, #3460 -->

!!! warning "Change for scripts"
    `POST` requires `species_key` and `phase_name` and refuses target values with `422`. `PUT` refuses target values as soon as a profile is linked, also as `null`. Set targets with `PATCH /species/{species_key}/phase-targets/phase`.

```json
POST /api/v1/t/my-garden/phase-control-profiles
{"name": "Tent vegetative", "species_key": "4711", "phase_name": "vegetative", "target_light_dimmer_percent": 75}
```

| Target field of the profile | Phase target of the garden | Accepted by the profile |
|-----------------------------|----------------------------|-------------------------|
| `target_photoperiod_hours` | `photoperiod_hours` | 0–24 h |
| `target_light_ppfd` | `light_ppfd_target` | 0–2000 µmol/m²/s |
| `target_temperature_day_c`, `target_temperature_night_c` | `temperature_day_c`, `temperature_night_c` | 5–45 °C; the day at most 12 °C warmer, the night at most 4 °C warmer |
| `target_humidity_day_percent`, `target_humidity_night_percent` | `humidity_day_percent`, `humidity_night_percent` | 0–100 % |
| `target_vpd_kpa` | `vpd_target_kpa` | 0–5 kPa or `null` (no VPD target) |
| `co2_enrichment_ppm` | `co2_ppm` | 0–2000 ppm or `null` (no dosing) |

All other fields are settings of the device and stay on the profile: `target_light_dimmer_percent`, `co2_only_during_lights_on`, `co2_min_ppfd_threshold`, `target_dli_mol`, `photoperiod_is_critical`, `dif_target_c`, `irrigation_frequency_per_day`, `irrigation_duration_seconds`, `transition_days`, `is_template`, `notes`. `PUT` changes only the fields you send; `null` leaves a device setting as it is.

The response contains the targets that apply and in addition:

| Field | Meaning |
|-------|---------|
| `is_linked` | `false`: not linked, a profile from before the change with targets of its own |
| `problems` | Why the profile cannot be applied at the moment, each with `code`, `field`, `reason` and `value`. Empty means it can |

| `problems[].code` | Meaning |
|-------------------|---------|
| `target_missing` | Neither the garden nor the catalogue states this target |
| `phase_doubled` | The catalogue has more than one growth phase of this name. None of its values applies therefore, and your garden states none of its own for this target |
| `target_out_of_range` | The profile does not accept the value |
| `day_too_warm`, `night_too_warm` | Day and night are too far apart |
| `phase_not_found` | The species no longer has a phase of this name; all targets are `null` |
| `species_not_available` | The species is deleted, or your garden may no longer see it; all targets are `null` |
| `targets_unreadable` | A stored record behind the targets is not valid; `reason` names it and the fields. All targets are `null`. If it is your own record, any change to the [targets of the phase](#eigene-phasenziele) repairs it: the value that is not valid is reset. If the night would then not be cooler than the day, the change answers `422`; set one of the two temperatures along with it |

A profile that is not linked still accepts target values with `PUT`; a target value of `null` is ignored there and the stored value stays. When you send `species_key` and `phase_name`, it is linked: the stored targets are dropped for good. Note them first. A link can be changed, but not removed.

`POST .../apply` notes the profile at the location and replaces the previous one. It switches no device. Its fields `target_dli_mol` and `dif_target_c` can contradict the garden's targets; this is not checked.

Errors: `404` for a species your garden may not see, for a phase the species does not have, and for a profile of another garden. `422` when species or phase is missing, when target values are not accepted, when the profile does not accept a target that applies, and when applying a profile with `problems`; `details[]` names each field. The names of your garden's phase targets, such as `photoperiod_hours`, are no fields here and are always refused with `422`. `409` when others keep changing the profile at the same time; try again then.

### Safety guarantees

**Value envelope:** every command, rule hit, schedule hit and override passes through the same backend chokepoint. A numeric value for an actuator without a configured `min_value`/`max_value` is refused (`422` for a direct command or override; the affected actuator is skipped and logged for the automatic control loop). If an envelope is configured, every value is automatically clamped into `[min_value, max_value]` — non-finite values (`NaN`/`Infinity`) are likewise never passed through unchanged.

**Time-limited override:** `POST /actuators/{key}/override` requires `expires_at` as a mandatory field. An `expires_at` that already lies in the past is rejected with `422` — there is no implicit default duration.

```json
POST /api/v1/t/my-garden/actuators/act_42/override
{
  "expires_at": "2026-07-11T10:00:00Z",
  "override_state": "on",
  "reason": "Manual ventilation before the weekend"
}
```

**Response (422) when `expires_at` has already passed:**

```json
{
  "error_id": "err_...",
  "error_code": "VALIDATION_ERROR",
  "message": "Manual override expires_at must be in the future.",
  "details": [],
  "timestamp": "2026-07-11T09:00:00.000000+00:00",
  "path": "/api/v1/t/my-garden/actuators/act_42/override",
  "method": "POST"
}
```

**Emergency stop — per-actuator fault tolerance:** `POST /emergency-stop` handles every affected actuator in isolation. If switching a single actuator fails, the call is not aborted. The response contains actuator keys:

- `stopped`, `forced_on`: the command was handed over to Home Assistant.
- `failed`: the device was not reached and must be switched by hand — Home Assistant unreachable, MQTT actuator (not yet implemented), manual actuator, refused value, or internal error. The stored state stays.
- `task_created`: the subset of `failed` for which a manual task was created.
- `automation_locked`: `false` if the emergency stop could not be stored. The automation is then **not** locked.

```json
{
  "scenario": "fire_alarm",
  "stopped": ["act_1", "act_3"],
  "forced_on": [],
  "failed": ["act_2"],
  "task_created": ["act_2"],
  "automation_locked": true
}
```

**Emergency stop — lock and release:** `GET /emergency-stop` returns the active emergency stops (`stops` with `key`, `scenario`, `triggered_at`) and every locked device (`devices` with `actuator_key`, `name`, `demand`, `fulfilled`). `demand` is `off`, `on` or `hold` (locked, not moved); `fulfilled` is `true` only when the demand was confirmed since the emergency stop. `false` means somebody has to check the device and switch it by hand if needed, even when `current_state` already matches. `POST /emergency-stop/lift` with `{"stop_keys": ["..."]}` lifts exactly the named ones and answers with the new status. Another emergency stop triggered in the meantime stays active.

| Response | Meaning |
|----------|---------|
| `404` | At least one key is unknown or belongs to another tenant; nothing was lifted. |
| `409 EMERGENCY_STOP_IN_PROGRESS` | The emergency stop is still switching devices. After an interruption it can be lifted after five minutes. |

**Command to a locked device:** if `POST /actuators/{key}/command` contradicts the emergency stop, it answers `409 ACTUATOR_LOCKED`. With `"confirm_locked": true` the command is executed; the automation stays locked. A contradicting override is always refused with this error. `GET /actuators/{key}/state` names the lock in `emergency_lock`.

**Command to an MQTT actuator:** `POST /actuators/{key}/command` answers `201` with `"success": false` as long as there is no MQTT connection; `event_source` is `fallback_task` if a task was created.

### See Also

- [Environment Control & Actuators — User Guide](../user-guide/actuator-control.md)
- [Sensors — User Guide](../user-guide/sensors.md)
- [Environment Variables — Environment Control & Actuators](environment-variables.md#environment-control-actuators-req-018)
- [Error Handling](../api/error-handling.md)

---

## Phase Definitions: Plants & Species per Phase <!-- FIX-01 -->

Two thin, read-only endpoints feed the two additional lists on the phase-definition detail page: which of your own plants are currently in a phase, and which species traverse that phase in the global catalog.

### List Species for a Phase Definition (Global)

Returns all species from the global catalog whose phase sequence includes the given phase definition. No tenant prefix — reference data like botanical families or the hardiness-zone catalog.

```
GET /api/v1/phase-definitions/{key}/species
```

Requires a valid JWT token; no separate role restriction.

**Path parameter:** `key` — the phase definition's key.

**Response (200):** a list of `PhaseDefinitionSpeciesResponse`. Empty if no species traverses this phase (no `404`).

```json
[
  {
    "key": "species/123",
    "scientific_name": "Solanum lycopersicum",
    "common_names": ["Tomate", "Tomato"],
    "common_names_i18n": { "de": ["Tomate"], "en": ["Tomato"] },
    "typical_duration_days": 30,
    "illustration": "phases/flowering.svg"
  }
]
```

| Field | Type | Meaning |
|------|-----|----------|
| `key` | string | The species' key |
| `scientific_name` | string | Scientific (binomial) name |
| `common_names` | list[string] | Common names |
| `common_names_i18n` | object | Common names per language code, see [Species: Language-Tagged Common Names](#species-language-tagged-common-names-common_names_i18n) |
| `typical_duration_days` | integer | This phase's typical duration for the species — the species' own duration where one is stated (see [Phase Sequence of a Species](#phasenablauf-einer-art)), otherwise `override_duration_days` from the phase-sequence entry, otherwise the phase definition's default |
| `illustration` | string | The phase definition's own illustration path (no per-species illustration yet) |

If a species is linked to the same phase definition through more than one phase sequence, it appears only once (de-duplicated by species key); a species-specific override, where set, takes precedence over the definition's default.

### Phase Sequence of a Species {#phasenablauf-einer-art}

Returns the phase sequence the species is bound to, with the values of **this species**. `null` if the species has none.

```
GET /api/v1/species/{species_key}/phase-sequence
```

Where the species deviates from the shared sequence in a phase, `override_duration_days`, `effective_duration_days` and `allows_harvest` of the entry already contain the species' value. The field `species_override` names the deviation; it is read-only and otherwise `null`:

```json
{ "duration_days": 49, "allows_harvest": null, "harvest_from_day": 14 }
```

`null` in `duration_days` or `allows_harvest` means: as in the shared sequence. `harvest_from_day` states the days in the phase after which harvest opens (the first day of the phase is day 0); `null` means: from the start of the phase. So `allows_harvest: true` alone does not mean that harvest is allowed today. `GET /api/v1/phase-sequences/{key}` still returns the shared values; `species_override` is always `null` there.

### Current phase and expected harvest of a plant {#current-phase-of-a-plant}

```
GET /api/v1/plant-instances/{plant_key}/phases/current
```

Besides the phase, the days in it and the next phase, the response names the expected start of harvest:

| Field | Type | Meaning |
|-------|------|---------|
| `expected_harvest_date` | date \| null | The day the harvest is expected to open: the start of the current phase plus the durations up to the harvest phase, with the species' own values. `null` when there is no single date (plant kept as a perennial, premature bolting, species without a harvest, removed plant) |
| `is_harvest_open` | boolean | The plant stands in a phase whose harvest has opened. `false` with a past date means the phase change is due |

### Climate and Nutrient Targets of a Plant's Current Phase {#ziele-der-aktuellen-phase}

```
GET /api/v1/plant-instances/{plant_key}/phases/current/targets
```

Use this endpoint instead of `GET /api/v1/profiles/…/{phase_key}` when you start from a plant: if its species follows a phase sequence, `phase_key` is not the key of a growth phase. Every role may read; the plant of another garden answers `404`. <!-- REQ-003, #3477 -->

| Field | Type | Meaning |
|-------|------|---------|
| `phase` | string | Name of the current phase, empty without a phase |
| `phase_key` | string \| null | The plant's phase key |
| `growth_phase_key` | string \| null | The species' growth phase the targets come from. `null` when the species has no growth phase of that name or more than one, when the phase key belongs to a phase of another species, or when your garden may not read the species |
| `requirement_profile` | object \| null | The catalogue's climate and light targets with the garden's own values, fields as in `GET /api/v1/profiles/requirements/{phase_key}` |
| `climate` | object \| null | The same targets per field with catalogue value, origin and notes, see [Own Phase Targets](#eigene-phasenziele). `null` without a phase |
| `nutrient_profile` | object \| null | Nutrient targets, fields as in `GET /api/v1/profiles/nutrients/{phase_key}` |

A profile of `null` means the catalogue has no value for this phase. The response is still `200`. The garden's own values are then only in `climate`.

### A Garden's Own Phase Targets {#eigene-phasenziele}

A garden can set climate and light targets per species and phase itself. The catalogue does not change. <!-- REQ-003 §3a, #3460 -->

| Method and path | Purpose | Role |
|-----------------|---------|------|
| `GET /api/v1/t/{tenant_slug}/species/{species_key}/phase-targets` | All phases of the species the garden has own values for (`phases`) | all |
| `GET /api/v1/t/{tenant_slug}/species/{species_key}/phase-targets/phase?phase_name=…` | Targets of one phase | all |
| `PATCH /api/v1/t/{tenant_slug}/species/{species_key}/phase-targets/phase?phase_name=…` | Set or reset values | grower, lead |

`phase_name` is the name of the phase, for example `vegetative`. The body of `PATCH` carries only the fields you want to change; `null` resets a field to the catalogue:

```json
{"photoperiod_hours": 16, "humidity_day_percent": null}
```

| Field | Unit | Limits |
|-------|------|--------|
| `light_ppfd_target` | µmol/m²/s | 0–2000 |
| `photoperiod_hours` | h | 0–24 |
| `temperature_day_c`, `temperature_night_c` | °C | −10 to 45 |
| `humidity_day_percent`, `humidity_night_percent` | % | 0–100 |
| `vpd_target_kpa` | kPa | 0–5 |
| `no_vpd_target` | — | `true`: the phase has no VPD target in this garden |
| `co2_ppm` | ppm | 0–2000 |

Under `targets`, the response names `value` (applies), `catalogue_value` and `source` per field:

| `source` | Meaning |
|----------|---------|
| `garden` | The garden's own value |
| `catalogue` | The catalogue's value |
| `climate` | VPD target only: calculated from the day temperature and humidity, because that is lower than the catalogue's target |
| `none` | The catalogue has no profile for the phase and the garden set nothing |

`notes` names what stands out without being refused: `far_from_catalogue`, `vpd_mismatch` (with `matching_humidity_percent`) and `night_not_cooler` (the catalogue changed, or two members saved at the same time). `phase_exists: false` means the species no longer has the phase; the values have no effect and can only be reset.

Errors: `403` for the role viewer, `404` for a species your garden may not read and, when setting, for an unknown phase, `422` outside the limits or when the night would not be cooler than the day (`details[].code`: `NIGHT_NOT_COOLER`, `value` is the night, `reference_value` the day). You can still set your own values to `null` for a species your garden may no longer read.

### List the Tenant's Active Plant Instances in a Phase Definition

Returns the calling tenant's **active** plant instances whose current phase resolves to the given phase definition. Tenant-scoped (SEC-001) — an empty tenant context is rejected server-side rather than returning another tenant's data.

```
GET /api/v1/t/{tenant_slug}/plant-instances/by-phase-definition/{phase_definition_key}
```

Requires a valid JWT token and an active tenant membership; any role may read.

**Response (200):** `PlantInstancesInPhaseResponse`. `items` is empty if none of the tenant's active plants are in this phase (no `404`).

```json
{
  "total": 2,
  "items": [
    {
      "key": "plant_instances/101",
      "instance_id": "T3-01",
      "plant_name": "Balcony Tomato",
      "species_key": "species/123",
      "species_scientific_name": "Solanum lycopersicum",
      "species_common_names": ["Tomato"],
      "species_common_names_i18n": { "en": ["Tomato"] },
      "location_key": "locations/5",
      "location_name": "South Balcony",
      "slot_key": "slots/12",
      "slot_label": "Row 2, Pot 3",
      "current_phase_key": "phase_sequence_entries/456",
      "current_phase_started_at": "2026-06-20T08:00:00Z"
    }
  ]
}
```

| Field | Type | Meaning |
|------|-----|----------|
| `total` | integer | Total number of plant instances returned |
| `items[].current_phase_key` | string \| null | Raw value of `PlantInstance.current_phase_key` — usually a `PhaseSequenceEntry` key; for older records it may still be a legacy `GrowthPhase` key |
| `items[].current_phase_started_at` | datetime \| null | Timestamp of the last phase transition — the basis for the "days in phase" count computed client-side on the detail page |

"Active" means `removed_on == null` — removed plants (see [Growth Phases — User Guide: Removing a Plant](../user-guide/growth-phases.md#pflanze-entfernen)) do not appear here. A plant is matched to the phase definition via its current phase-sequence assignment (`PhaseSequenceEntry.phase_definition_key`); for legacy data without a phase sequence, a fallback via the shared canonical phase name of a legacy `GrowthPhase` additionally applies.

!!! note "No `days_in_phase` field in the response"
    Days in phase are deliberately **not** returned by the backend; the UI derives them from `current_phase_started_at` instead, so the value stays current without a re-fetch.

**Route order:** `/by-phase-definition/{phase_definition_key}` is declared **before** `/{key}` in the router so the literal path is not accidentally captured as a plant key (the same pattern used for `/survival-stats` above).

### See Also

- [Growth Phases — User Guide: Phase Definition Detail View](../user-guide/growth-phases.md#phasendefinition-detailansicht)
- [Master Data: Plant Species — User Guide](../user-guide/plant-management.md)
- [Error Handling](../api/error-handling.md)

---

## Plans and quotas of a tenant <!-- REQ-056 §7 / Issue #2142 --> {#plaene-und-kontingente}

Every tenant points at exactly one plan with `plan_key`. A plan sets a limit per quota or leaves it empty (`null` = the server setting). The seeded plan `standard` leaves everything empty and is the plan of every tenant nothing else is assigned to. The responses of `GET /api/v1/tenants/{slug}` and `GET /api/v1/admin/platform/tenants` additionally carry `plan_key`.

| Quota (`dimension`) | Server setting when `null` | `0` means | Refusal |
|---|---|---|---|
| `members` | `TENANT_MAX_MEMBERS_CEILING` (never above it) | — (at least `1`) | `422 MEMBER_LIMIT_REACHED` |
| `service_accounts` | `TENANT_MAX_SERVICE_ACCOUNTS` | — (at least `1`) | `422 SERVICE_ACCOUNT_LIMIT_REACHED` |
| `storage_mb` | `STORAGE_TENANT_QUOTA_MB` | unlimited | `409 STORAGE_QUOTA_EXCEEDED` |
| `photos_per_instance` | `STORAGE_MAX_PHOTOS_PER_INSTANCE` | unlimited | `409 PHOTO_QUOTA_EXCEEDED` |
| `plant_identities` | `SOCIAL_MAX_IDENTITIES_PER_TENANT` | — (at least `1`) | `422 PLANT_IDENTITY_LIMIT_REACHED` |
| `ai_calls_per_user_day` | `AI_BUDGET_USER_CALLS_PER_DAY` | budget off | `429 AI_BUDGET_EXCEEDED` |
| `ai_calls_per_tenant_day` | `AI_BUDGET_TENANT_CALLS_PER_DAY` | budget off | `429 AI_BUDGET_EXCEEDED` |
| `ai_tokens_per_tenant_day` | `AI_BUDGET_TENANT_TOKENS_PER_DAY` | budget off | `429 AI_BUDGET_EXCEEDED` |

!!! warning "`0` means unlimited, not \"nothing allowed\""
    For `storage_mb` and `photos_per_instance`, `0` lifts the limit entirely; for the three AI budgets, `0` switches the budget off — again no limit. A plan therefore cannot set these dimensions to "none at all". The plan response lists such dimensions in the field `unlimited`, and the security audit marks a change to `0` as `to_unlimited`.

Every quota has an upper bound (e.g. `storage_mb` at most 10,000,000, `ai_tokens_per_tenant_day` at most 10¹²); above it the API answers `422`. The effective member limit is `min(max_members, plan.members ?? ceiling, TENANT_MAX_MEMBERS_CEILING)`. The platform tenant always follows the server settings and takes no plan (`422`). A tenant whose plan document is missing or corrupt falls back to the default plan, then to the server setting, never to "unlimited"; a corrupt plan is also left out of the plan listing.

### Read a tenant's plan and usage

`GET /api/v1/tenants/{slug}/entitlements` — every member. `ai_calls_per_user_day.used` is your own usage; `service_accounts` and `ai_tokens_per_tenant_day` are listed for a lead only. `limit: null` = unlimited, `used: null` = counted per plant or not readable right now.

```json
{
  "plan": {"key": "standard", "name": "Standard"},
  "limits": [
    {"dimension": "members", "limit": 50, "used": 12},
    {"dimension": "storage_mb", "limit": 2048, "used": 731},
    {"dimension": "photos_per_instance", "limit": 50, "used": null},
    {"dimension": "plant_identities", "limit": 50, "used": 3},
    {"dimension": "ai_calls_per_user_day", "limit": 50, "used": 3},
    {"dimension": "ai_calls_per_tenant_day", "limit": 500, "used": 41}
  ]
}
```

### Manage plans (platform admin)

| Method | Path | Effect |
|---|---|---|
| `GET` | `/api/v1/admin/platform/plans` | every plan with `tenant_count` |
| `POST` | `/api/v1/admin/platform/plans` | create a plan (`201`; `409` for a taken `key`; `422` out of range or `members` above the ceiling) |
| `PATCH` | `/api/v1/admin/platform/plans/{plan_key}` | change name, description, single quotas (`name: null` is `422`); `is_default: true` makes it the default of new tenants |
| `DELETE` | `/api/v1/admin/platform/plans/{plan_key}` | delete (`204`); `409 RESOURCE_IN_USE` while a tenant uses it or it is the default |
| `PATCH` | `/api/v1/admin/platform/tenants/{key}` with `plan_key` | assign a plan (`422` for an unknown plan, a tenant being erased or the platform tenant; `409 WRITE_CONFLICT` when the plan is deleted at the same moment) |
| `GET` | `/api/v1/admin/platform/tenants/{key}` | the tenant with `entitlements` over every quota |

`key` matches `^[a-z][a-z0-9_-]{1,39}$` and is immutable. None of these actions asks for a password confirmation; each writes a security-audit entry (`plan_created`, `plan_changed` with `changed_fields` and — for quotas — `limit_changes` with old and new value, `plan_deleted`, `tenant_plan_changed` with `old_plan_key` and `plan_key`). Light mode has none of these routes.

### Duplicate catalogue entries

List and resolve shared catalogue entries with the same name. Platform admins only, in light mode as well. <!-- REQ-001 §3 -->

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/admin/catalogue-duplicates` | groups of entries with the same name: `catalogue`, `label`, `label_parts` (the same names one by one: `code`, `display_name`, `display_name_de`), `resolved_by` (`rename` or `remove`) and `rows` with `key`, `name`, `created_at`, `dependents` and `differences` (differing fields) |
| `PATCH` | `/api/v1/admin/catalogue-duplicates/{catalogue}/{key}` | change the name (`{"name": "…"}`, `204`); `409 DUPLICATE_ENTRY` when it is taken (`details[0].existing` names the existing entry, `existing_parts` one by one with display names) |
| `DELETE` | `/api/v1/admin/catalogue-duplicates/{catalogue}/{key}` | remove a duplicate without a name of its own (`204`); `409 RESOURCE_IN_USE` while gardens refer to it (`details[0].references`) or when it is the only entry (`details[0].code: catalogue_entry_not_duplicated`) |

`catalogue` is `cultivars`, `substrates`, `phase_sequences`, `phase_sequence_entries`, `lifecycle_configs`, `growth_phases`, `nutrient_plans`, `workflow_phases` or `task_templates`.

### Exporting and importing a tenant <!-- REQ-056 §8 / Issue #2138 --> {#mandanten-export-import}

Steps, archive content and refusals are described in the runbook [Exporting and importing a tenant](../deployment/tenant-export-import.md). All routes exist in full mode only; none accepts an API key or a service account (`403`).

| Method | Path | Who | Effect |
|---|---|---|---|
| `POST` | `/api/v1/tenants/{slug}/exports` | lead ∧ management + confirmation (`tenant_export`) | request an export (`202`); in `active` and `pending_deletion`. `409 EXPORT_ALREADY_RUNNING` while one runs; `429` from the `TENANT_EXPORTS_PER_DAY`+1st in 24 h; an unknown slug and a missing permission are the same `403` |
| `GET` | `/api/v1/tenants/{slug}/exports` | lead ∧ management | own exports, newest first (paginated) |
| `GET` | `/api/v1/tenants/{slug}/exports/{export_key}/download` | whoever requested it | the archive as ZIP; `404` after expiry (`RETENTION_EXPORT_FILE_RETENTION_HOURS`) |
| `POST` | `/api/v1/admin/platform/tenants/{key}/exports` | platform admin + confirmation | export in every state but `deleted` |
| `GET` | `/api/v1/admin/platform/tenants/{key}/exports` (`…/{export_key}/download`) | platform admin | own exports or the archive |
| `POST` | `/api/v1/admin/platform/tenant-imports` | platform admin + confirmation (`tenant_import`, target `archive:<the first 32 hex digits of the file's SHA-256>`, checked before the file is read) | the archive as `multipart/form-data` (`archive`, confirmation fields); creates only the import record and triggers the pre-check, no garden yet. `202` with `status: pending`, `verified: null`. For one hour the confirmation counts as that of whoever uploaded. `member_mapping` or `plan_key` on the upload → `422 VALIDATION_ERROR` (both belong to the start). The pre-check ends with `awaiting_start` or with `failed` and `failure_reason` (`IMPORT_FORMAT_UNSUPPORTED`, `IMPORT_FORMAT_OUTDATED`, `IMPORT_CHECKSUM_MISMATCH`, `IMPORT_UNDECLARED_REFERENCE`, `IMPORT_MISSING_CATALOG_ENTRIES`, `IMPORT_AMBIGUOUS_CATALOG_ENTRIES`, `IMPORT_SPECIES_ALREADY_EXISTS`, `IMPORT_DOCUMENT_INVALID`, `IMPORT_STORAGE`, `IMPORT_ABANDONED`) and up to 200 `failure_entries`; `413` above `TENANT_IMPORT_MAX_UPLOAD_MB`; `503 IMPORT_STORAGE` when the file storage does not take the archive (the record then ends `failed`) |
| `POST` | `/api/v1/admin/platform/tenant-imports/{import_key}/confirm` | platform admin + confirmation (`tenant_import`, target from `step_up_target`) | JSON with `current_password`, `step_up_token` or `step_up_code`, without the file; your own confirmation holds for one hour, only for you and this archive, and does not extend the waiting time. Only in `pending`, `validating` and `awaiting_start`, otherwise `409 IMPORT_NOT_STARTABLE`; `200` with the import |
| `POST` | `/api/v1/admin/platform/tenant-imports/{import_key}/start` | platform admin with an own confirmation (at most one hour old) | JSON `{"member_mapping": {"<old user_key>": {"email": "…", "role": "lead\|grower\|viewer", "admin_scopes": […]}}, "plan_key": "…"}` (both optional, unknown fields → `422`); `202` with `status: queued`, the caller becomes `started_by_user_key` and acting admin. Refusals in this order: `409 IMPORT_NOT_STARTABLE`, `401 IMPORT_CONFIRMATION_REQUIRED`, `422 IMPORT_MEMBER_NOT_FOUND` (rows in `details`), `422 VALIDATION_ERROR` (plan), `422 MEMBER_LIMIT_REACHED`; `503 IMPORT_DISPATCH_FAILED` when handing over to the worker fails. A failed run (`IMPORT_CHECKSUM_MISMATCH`, `IMPORT_MEMBER_NOT_FOUND`, `FORBIDDEN`, quota codes, `IMPORT_FAILED`) returns to `awaiting_start` |
| `POST` | `/api/v1/admin/platform/tenant-imports/{import_key}/care-plans` | platform admin as a person (no API key) | generates the shared care plans the refusal of this import names in `catalogue_refusals[].care_plan`; no body. Answer: `name` and `outcome` per plan (`created`, `exists`, `unavailable`, `postponed`: more than 20 at once, call again). An existing plan stays as it is. Rate limit as for the upload (see [Settling catalogue entries](../deployment/tenant-export-import.md#settling-catalogue-entries)) |
| `GET` | `/api/v1/admin/platform/tenant-imports` | platform admin as a person (no API key, not in light mode) | list of every pre-check and import, newest first (`offset`, `limit` 1–200, default 50): `key`, `status`, `phase`, `verified`, `requested_at`, `started_at`, `completed_at`, `source_name`, `source_slug`, `target_tenant_key`/`_name`/`_slug`, `requested_by_user_key`/`_name`, `started_by_user_key`/`_name`, `failure_reason`, `failure_entries`; never members or their number |
| `GET` | `/api/v1/admin/platform/tenant-imports/{import_key}` | platform admin | state (`pending`, `validating`, `awaiting_start`, `queued`, `running` with `phase` `validating`/`writing`, `completed`, `failed`, `expired` after 24 hours without a start, `cleanup_pending`), report (`report`: count per collection), `target_tenant_key`, `verified`, `step_up_target`, `member_count`, `members_visible`, `confirmed_until`, `requested_by_user_key`, `started_by_user_key`, `failure_reason`, `failure_entries`, `source_name`, `source_slug`; `members` only with an own confirmation |

The body carries the confirmation as for a deletion (`current_password`, `step_up_code` or `step_up_token`). An export request (`status`: `pending` → `running` → `completed` / `failed` with `failure_reason` `too_large`, `internal_error`, `storage_unavailable`, `tenant_not_exportable` → `expired`) names its size (`size_bytes`), rows per archive part (`counts`) and `expires_at`. Security log: `tenant_export_requested`, `tenant_export_downloaded` (every download), `tenant_import_requested`, `tenant_imported`. An imported tenant is in the state `importing` until its last row is written and reachable for nobody.

### Organizations per account

`POST /api/v1/tenants` refuses once the account owns `TENANT_MAX_ORGANIZATIONS_PER_USER` organizations (counted in every state but `deleted`): `422 ORGANIZATION_LIMIT_REACHED` (until now `422 VALIDATION_ERROR`). This is a limit of the account, not a plan quota.
