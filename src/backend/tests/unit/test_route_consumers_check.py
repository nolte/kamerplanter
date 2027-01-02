"""Tests for the route-consumer inventory (``scripts/check_route_consumers.py``).

**What is under test.** The reverse of the join
``test_frontend_calls_served_check.py`` covers: not "does every call reach a
route" but "does every route reach a consumer" (#1478, of which #1416 was one
instance). Three things have to hold for the number it prints to mean anything.

*The route operand must not drift from the one already trusted.* This script
walks the mounted app a second time, because it needs the route **object** — the
owning module and the auth gate — and the sibling's :func:`collect_mounted_routes`
returns bare ``(method, path)`` pairs. Two walks of FastAPI's ``_IncludedRouter``
nesting is exactly how a second, quietly different route table gets into a
repository, so :class:`TestTheRouteOperand` asserts the two walks agree on the
real app, set for set. ``include_router`` does not flatten: read ``app.routes``
directly and you get six routes instead of 800, and every number here becomes
fiction — so both operands are size-checked too, an empty side being a broken
scan and never a pass.

*The join must actually discriminate.* A suffix match with no floor matches
everything: ``/{}`` is a suffix of half the route table. :class:`TestTheJoin`
pins the floor from both sides — a three-segment suffix counts, a two-segment one
does not, and a route shorter than three segments is matched by its whole
remainder rather than being made unreachable by its own length.

*The registry must not be able to hide anything silently.* An exemption without a
stated reason is indistinguishable from an oversight, and an exemption nobody
prunes hides the next dead route. :class:`TestTheExemptionRegistry` pins both:
the loader refuses a reasonless entry, and an entry whose operation gained a
consumer is reported as stale rather than left standing.

**The controls are constructed, not pinned to today's tree**, except where the
measurement itself is the point: :func:`test_the_measured_candidate_count` records
800 mounted operations — 797 when #1478 was filed, plus the two write routes
#1461/#1460 added when generation moved off the read path, minus the global
dashboard summary #1853 removed, plus ``POST /users/me/step-up-code`` and
``POST /users/me/step-up/oidc`` (#1815) — and a change
to it should be *noticed*. Everything else runs against miniature inputs, so a
triage decision that legitimately gives a route a consumer does not turn this file
red for the wrong reason.

Traces to #1478 / #1416 (no TC-ID: a source-tree instrument is not a user-facing
case).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI

from tests.support.repo_scripts import find_repo_root, load_repo_script

checker = load_repo_script("check_route_consumers")
sibling = load_repo_script("check_frontend_calls_served")

REPO_ROOT = find_repo_root(Path(__file__).resolve())


def build_app() -> FastAPI:
    """A real app mounted the way the production one is: nested prefixes.

    Built with the real ``include_router`` so the wrappers the walk has to see
    through are real ``_IncludedRouter`` objects rather than a hand-written
    double inventing a shape production never has.
    """
    plants = APIRouter(prefix="/plants")

    @plants.get("/{key}/photos")
    async def list_photos(key: str) -> dict[str, str]:
        return {"key": key}

    @plants.post("/{key}/photos")
    async def add_photo(key: str) -> dict[str, str]:
        return {"key": key}

    tenant = APIRouter(prefix="/t/{tenant_slug}")
    tenant.include_router(plants)

    species = APIRouter(prefix="/species")

    @species.get("")
    async def list_species() -> list[str]:
        return []

    api = APIRouter(prefix="/api/v1")
    api.include_router(tenant)
    api.include_router(species)

    app = FastAPI()
    app.include_router(api)
    return app


def write_surface(root: Path, name: str, body: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(body, encoding="utf-8")


@pytest.fixture
def constructed(tmp_path: Path) -> tuple[list, list]:
    """A mini app plus one consumer surface naming exactly one of its paths.

    ``/plants/{}/photos`` is written down; ``/species`` is not. That asymmetry is
    what makes the positive and the negative control below mean opposite things
    on the *same* run, rather than two runs that could both be wrong.
    """
    write_surface(
        tmp_path / "ui",
        "gallery.ts",
        "const load = () => client.get(`/plants/${key}/photos`);\n",
    )
    surfaces = (("ui", "ui", ("**/*.ts",)),)
    operations = checker.collect_operations(build_app())
    references = checker.collect_references(tmp_path, surfaces)
    return operations, references


class TestTheRouteOperand:
    """The second walk of the mounted app must not drift from the first."""

    def test_it_agrees_with_the_sibling_walk_on_the_real_app(self) -> None:
        """Set for set, on the production app — not on a double.

        The sibling's walk is the one #1339 hardened and the one a required gate
        already runs. If this script's walk ever disagrees with it, one of the
        two is wrong about what the app serves, and the inventory's denominator
        is fiction.
        """
        backend_dir = REPO_ROOT / "src" / "backend"
        app = checker.load_app(backend_dir)

        mine = {(op.method, op.path) for op in checker.collect_operations(app)}
        theirs = {pair for pair in sibling.collect_mounted_routes(app) if pair[1].startswith(checker.API_PREFIX)}

        assert mine, "the walk found no operations — a broken scan, never a pass"
        assert theirs, "the sibling walk found no routes — a broken scan"
        assert mine == theirs

    def test_the_measured_candidate_count(self) -> None:
        """830 mounted ``/api/v1`` operations (full mode).

        Pinned deliberately. The candidate *count* moves with every triage
        decision and is not pinned anywhere; the denominator moving is a route
        added or removed, which is worth seeing — and it is exactly what this
        assertion made visible here.

        797 was the figure #1478 was filed on. #1461/#1460 added the two routes
        that took generation off the read path, and nothing else:

        * ``POST /t/{tenant_slug}/ai/daily-tip/refresh``
        * ``POST /t/{tenant_slug}/glossary/term/{slug}/generate``

        #1853 removed ``GET /dashboard/summary``, which read any tenant's
        dashboard from a ``?tenant_key=`` the caller chose.

        +1: ``POST /users/me/step-up-code`` (#1815) — the e-mailed step-up code
        of an account without a local password; consumed by ``requestStepUpCode``
        in ``src/frontend/src/api/endpoints/auth.ts``.

        +1: ``POST /users/me/step-up/oidc`` (#1815) — the fresh OIDC
        re-authentication of a federated account's step-up.

        +1: ``POST /privacy/email-change/revert`` (#1848) — the revert link the
        notice to the previous address carries; consumed by ``revertEmailChange``
        in ``src/frontend/src/api/endpoints/privacy.ts``.

        +1: ``GET /privacy/erasure-preview`` (#1824, AK-FK-06) — the tenants an
        account erasure takes along, shown before the person confirms; consumed
        by ``getErasurePreview`` in the same file.

        +1: ``GET /admin/platform/users/{key}/erasure-preview`` (#1961) — the same
        preview for the target of a platform admin's deletion; consumed by
        ``getAdminUserErasurePreview`` in ``src/frontend/src/api/endpoints/adminPlatform.ts``.

        +1: ``GET /admin/platform/erasures/{erasure_key}`` (#1949) — the status of the account
        erasure the admin deletion now only accepts (202); consumed by ``getAdminErasureStatus``
        in the same file.

        +1: ``POST /auth/resend-verification`` (#2037) — a fresh verification mail for an
        unverified account; consumed by ``resendVerification`` in
        ``src/frontend/src/api/endpoints/auth.ts``.

        +1: ``GET /admin/platform/security-audit`` (#2111) — the platform admin's read of the persistent
        security audit; no page consumes it yet (a reported candidate of ``check_route_consumers.py``, read
        through the API directly).

        +4: ``/admin/ha-entity-grants/tenants/{tenant_key}`` GET/POST, ``…/inventory`` GET and
        ``…/{entity_id}`` DELETE (#2112) — the platform admin's per-tenant Home Assistant entity
        allowlist; inventory, grant and revoke are consumed by
        ``src/frontend/src/api/endpoints/adminHaEntityGrants.ts``, the plain grant list is read
        through the API directly (a reported candidate).

        +2: ``POST /tenants/{tenant_slug}/erasure/cancel`` and
        ``POST /admin/platform/tenants/{key}/erasure/cancel`` (#2123) — cancelling a
        scheduled tenant deletion; the admin one is consumed by ``cancelAdminTenantErasure``
        in ``src/frontend/src/api/endpoints/adminPlatform.ts``, the tenant one is API-only.

        +4: ``/t/{tenant_slug}/service-accounts`` GET/POST, ``…/{service_account_key}/rotate-key`` POST
        and ``…/{service_account_key}`` DELETE (#2137) — a tenant's service accounts; API-only today
        (REQ-023 §5b.0, the frontend §5b.10 is open), so all four are reported candidates.

        +1: ``POST /t/{tenant_slug}/ai/knowledge/ask`` (#2175) — the knowledge question behind the KI
        admission. Its predecessor ``POST /knowledge/ask`` is gone, but it was never in this count: the
        knowledge router mounts only with ``KNOWLEDGE_SERVICE_ENABLED``, which the test defaults leave off.
        No consumer in the tree, like the route it replaces (a reported candidate).

        −2: ``POST /public/ai/ask`` and ``GET /public/ai/health`` are mounted in
        light mode only since PR #2208 (REQ-031 §5.3); the full-mode app this
        inventory imports no longer carries them.

        +1: ``GET /calendar/feeds/{key}/feed.ics`` (#2226) — the public iCal fetch, mounted
        again after it had been deleted in March 2026 while ``ical_url`` kept pointing at it.
        Its consumers are calendar apps holding the subscription URL, not the frontend
        (a reported candidate).

        +6: ``/admin/platform/plans`` GET/POST, ``…/{plan_key}`` PATCH/DELETE,
        ``GET /admin/platform/tenants/{key}`` and ``GET /tenants/{tenant_slug}/entitlements``
        (#2142, REQ-056 §7.6/§7.7) — the plan catalogue and a tenant's quotas; consumed since
        REQ-056 AK-45 by ``src/frontend/src/api/endpoints/adminPlans.ts``, ``fetchAdminTenantDetail``
        in ``adminPlatform.ts`` and ``getTenantEntitlements`` in ``tenants.ts`` (no longer candidates).

        +2: ``GET /system/takeover-status`` and ``POST /system/takeover`` (#1855, REQ-027 §7a) — the
        take-over of a former light-mode installation's data; consumed by ``getTakeoverStatus`` and
        ``decideTakeover`` in ``src/frontend/src/api/endpoints/system.ts``.

        +8: the tenant export and import (#2138, REQ-056 §8), measured 2026-10-12 as the exact set
        difference against ``origin/develop`` (822 → 830, before #1855's +2 above):
        ``/tenants/{tenant_slug}/exports`` POST/GET,
        ``…/exports/{export_key}/download`` GET, ``/admin/platform/tenants/{key}/exports`` POST/GET,
        ``…/exports/{export_key}/download`` GET, ``POST /admin/platform/tenant-imports`` and
        ``GET /admin/platform/tenant-imports/{import_key}``. Measured then without a consumer; since the export
        card (``api/endpoints/tenants.ts``) and the import page (``api/endpoints/adminTenantImports.ts``,
        ``AdminTenantImportsPage``) the tenant routes and the two import routes are consumed (corrected 2026-12-06,
        F-17); the admin export routes stay API-only (runbook ``docs/*/deployment/tenant-export-import.md``).

        +4: the garden plan (REQ-053 WP 1.8, #2327): ``GET /t/{slug}/sites/{key}/plan``, ``PUT …/plan/boundary``,
        ``POST …/plan/batch`` and ``GET …/plan/audit``. The editor that consumes them is WP 2.1+ (frontend), open —
        so all four are reported candidates until it lands.

        +10: the single resources of the plan (REQ-053 WP 1.9, #2328):
        ``GET|POST /t/{slug}/sites/{key}/garden-objects``, ``GET|PATCH|DELETE /t/{slug}/garden-objects/{key}``,
        ``PATCH /t/{slug}/locations/{key}``, ``GET …/summary``,
        ``POST …/status``, ``POST …/slots/batch`` and ``PATCH /t/{slug}/slots/{key}``. Their consumer is the bed
        view and the editor (WP 2.x/3.x, frontend), open — all ten are reported candidates until it lands.

        +1: the layout preview (REQ-053 WP 3.1, #2391): ``POST /t/{slug}/locations/{key}/planting-layout/preview``.
        Its consumer is the planting dialog (WP 3.6, frontend), open — a reported candidate until it lands.

        +6: the care log (REQ-053 WP 4.1, #2400): ``GET|POST /t/{slug}/care-events``, ``GET …/{key}``,
        ``POST …/{key}/supersede``, ``…/void`` and ``…/redact``. Their consumer is the history tab and the field
        mode (WP 4.4/4.5, frontend), open — all six are reported candidates until it lands.

        +5: the reservation and bed actions (REQ-053 WP 3.2, #2392): ``POST|DELETE /t/{slug}/planting-runs/{key}/
        plan-slots[/{slot_key}]``, ``GET /t/{slug}/locations/{key}/plantings``, ``POST …/clear`` and
        ``POST …/quick-planting``. Their consumers are the planting dialog and the field mode (WP 3.6/5.1,
        frontend), open — all five are reported candidates until it lands.

        +1: the "for every plant" fan-out (REQ-053 WP 4.2, #2412): ``POST /t/{slug}/tasks/{key}/fan-out``. Its
        consumer is the bed care tab's create dialog (WP 4.4, frontend), open — a reported candidate until it lands.

        +3: the garden-plan exports (REQ-053 WP 5.2, #2431): ``GET /t/{slug}/sites/{key}/plan/render.svg``,
        ``GET …/plan/export`` and ``GET /t/{slug}/print/garden-plan/{site_key}``. Their consumer is the export dialog
        (WP 5.3, frontend), open — all three are reported candidates until it lands.

        +4: the bed-level rotation (REQ-053 WP 3.4, #2394): ``POST /t/{slug}/locations/{key}/validate-planting``,
        ``GET …/rotation``, ``POST …/history/backfill`` and ``DELETE …/history/backfill/{care_event_key}``. Their
        consumers are the planting dialog (WP 3.6) and the history tab (WP 4.5, frontend), open — all four are
        reported candidates until it lands.

        +1: the combined bed history (REQ-053 WP 4.5, #2423): ``GET /t/{slug}/locations/{key}/history``. The history
        tab (``features/gardenPlanner/history/``) consumes it, so it is no candidate; the count is of mounted
        operations, which is why it still rises. The same tab consumes ``GET …/rotation`` and the backfill pair.

        +1: the plan import (REQ-053 WP 5.3, #2432): ``POST /t/{slug}/sites/{key}/plan/import``. Its consumer is the
        import wizard (``features/gardenPlanner/io``), which lands in the same change - the operation is consumed.

        +1: the plant states of a bed (REQ-053 WP 3.7, #2397): ``GET /t/{slug}/locations/{key}/plant-states``. Its
        consumer is the bed view's plan tab (``features/gardenPlanner/planting/plantStateApi.ts``), which lands in the
        same change - the operation is consumed.

        +6: the irrigation zones (REQ-053 WP 7.1, #2467): ``GET|POST /t/{slug}/sites/{key}/irrigation-zones``,
        ``GET|PATCH|DELETE /t/{slug}/irrigation-zones/{key}`` and ``PUT …/{key}/locations``. Their consumer is the
        zone panel (WP 7.6, frontend), open - all six are reported candidates until it lands.

        +2: the zone status and the watering round (REQ-053 WP 7.3, #2469):
        ``GET /t/{slug}/irrigation-zones/{key}/status`` and ``POST …/{key}/log-watering``. Same open consumer
        (the zone panel, WP 7.6 / 7.7).

        +5: the bed templates (REQ-053 WP 7.8/7.9, #2474, #2475): ``GET|POST /t/{slug}/bed-templates``,
        ``PATCH|DELETE /t/{slug}/bed-templates/{key}`` and ``POST /t/{slug}/sites/{key}/plan/place-template``. Their
        consumer is the template picker (WP 7.10, frontend), open - all five are reported candidates until it lands.

        +1: the mixed-culture create (REQ-053, #2463): ``POST /t/{slug}/planting-runs/mixed-culture``. The planting
        dialog (``features/gardenPlanner/planting/plantingApi.ts``) consumes it in the same change.

        +2: the plan underlay (REQ-053 WP 7.14, #2480): ``PUT|DELETE /t/{slug}/sites/{key}/plan/underlay``. The
        underlay dialog (``features/gardenPlanner/underlay/underlayApi.ts``, WP 7.15) consumes both in the same
        change. The PDF option (``underlay=true``) is a query parameter of an existing route, not a new operation.

        +2: the snapshots of a replace import (REQ-053 WP 7.19, #2485): ``GET /t/{slug}/sites/{key}/plan/snapshots``
        and ``POST …/plan/snapshots/{audit_key}/restore``. The import wizard (``features/gardenPlanner/io/``)
        consumes both in the same change. (WP 7.18 adds query parameters to existing operations, no route.)

        +1: the new season (REQ-053 WP 7.16/7.17, #2482, #2483): ``POST /t/{slug}/sites/{key}/plan/new-season``. The
        season dialog (``features/gardenPlanner/season/``) consumes it in the same change.

        +1: the rotation matrix of a site (REQ-053 WP 8.12, #2655): ``GET /t/{slug}/sites/{key}/rotation-matrix``. Its
        consumer, the matrix view, is the next package of the lane (WP 8.13, #2656); until it lands the route is
        reachable through the API and the OpenAPI document only.

        +1: the follow-up crop recommendation (REQ-053 WP 8.14, #2657): ``GET /t/{slug}/locations/{key}/
        succession-recommendation``. The history tab consumes it in the same change.

        +1: the soil analyses of a bed (REQ-053 WP 8.7, #2650): ``GET /t/{slug}/locations/{key}/soil-analyses``. Its
        consumer is the analysis history in the soil tab (``features/gardenPlanner/bed/bedApi.ts``, WP 8.8, #2651).

        +1: the companion layer of a bed (REQ-053 WP 8.15, #2658): ``GET /t/{slug}/locations/{key}/companion-edges``.
        Its consumer, the "Mischkultur" layer of the plan renderer, is the second member of the same group (#2659).

        +4: the photos of a bed (REQ-053 WP 8.18, #2661): ``GET|POST /t/{slug}/locations/{key}/photos``,
        ``PUT …/photos/cover`` and ``DELETE …/photos/{attachment_id}``. Their consumer, the gallery tab, the cover in
        the bed header and field mode, is the next package of the group (WP 8.19, #2662).

        +1: the CSV bed list import (REQ-053 WP 8.26, #2669): ``POST /t/{slug}/sites/{key}/beds/import-csv``. Its
        consumer, the CSV step of the import wizard, is the second member of the same group (WP 8.27, #2670).

        +2: the decision on a suggested task (REQ-053 WP 8.17, #2660, GP-API-040): ``POST /t/{slug}/tasks/{key}/
        accept-suggestion`` and ``…/dismiss-suggestion``. The suggestions section of the bed care tab
        (``features/gardenPlanner/care/careApi.ts``) consumes both in the same change.

        +2: the template exchange (REQ-053 WP 9.9, #2749, GP-API-070/071): ``GET /t/{slug}/bed-templates/{key}/
        export`` and ``POST /t/{slug}/bed-templates/import``. The template panel
        (``features/gardenPlanner/templates/templateExchange.ts``) consumes both in the same change.

        +1: "rain - skipped" of a watering round (REQ-053 WP 9.13, #2753, GP-FR-117): ``POST /t/{slug}/
        irrigation-zones/{key}/rain-skipped``. The watering-round dialog (``features/gardenPlanner/zones/zonesApi.ts``,
        ``logZoneRainSkipped``) consumes it in the same change.

        +3: sowing and thinning a row or zone (REQ-053 WP 10.9, #2830, Anhang A 60): ``PUT /t/{slug}/slots/{key}/
        sowing``, ``GET …/slots/{key}/thinning`` and ``POST …/slots/{key}/thinning``. The planting tab
        (``features/gardenPlanner/planting/plantingApi.ts``: ``sowSlot``, ``getThinningPlan``, ``thinSlot``) consumes
        all three in the same change.

        +1: the bed QR label (REQ-053 GP-UX-028 / GP-FR-052, #2899): ``GET /t/{slug}/print/location-label/
        {location_key}``. The bed view's label dialog (``api/endpoints/print.ts``, ``downloadLocationLabelPdf``)
        consumes it in the same change.

        +2 (2026-11-23): the manual weather fetch and its status (REQ-046 §3.6a, #2934, F-13):
        ``POST /admin/weather-providers/fetch`` and ``GET /admin/weather-providers/fetch-status``. Consumed
        since F-14 (sprint 0003) by ``triggerWeatherFetch`` and ``getWeatherFetchStatus`` in
        ``src/frontend/src/api/endpoints/adminWeatherProviders.ts`` — the installation's weather card
        (``WeatherFetchPanel``); no longer candidates.

        +2 (2026-11-25): the list projections of #3015: ``GET /t/{slug}/locations/options`` and
        ``POST /t/{slug}/tasks/batch/reopen``. Consumed in the same change by ``listAllLocationOptions``
        (``api/endpoints/sites.ts``) and ``reopenTasksWithUndo`` (``features/gardenPlanner/care/careApi.ts``).

        +1 (2026-11-27): the cause-class options of the termination dialog (REQ-003 E5/E6, #2888 F-19):
        ``GET /t/{slug}/plant-instances/{key}/termination-options``. Consumed in the same change by
        ``getTerminationOptions`` (``api/endpoints/plantTermination.ts``) from ``TerminationDialog``.

        +2 (2026-11-27): the soil hazards of a bed (AP-API-012, REQ-054 §5.2, #2888 F-20):
        ``POST /t/{slug}/locations/{key}/soil-hazards`` and ``DELETE …/soil-hazards/{hazard}``. Consumed in the
        same change by ``recordSoilHazard`` / ``takeOverLossAsSoilHazard`` and ``removeSoilHazard``
        (``features/gardenPlanner/bed/soilHazardApi.ts``) from the soil tab and the offer after a loss.

        +2 (2026-12-06): the confirmation and the start of a pre-checked tenant import (F-17, #3140):
        ``POST /admin/platform/tenant-imports/{import_key}/confirm`` and ``…/{import_key}/start``. The import page
        consumes them in F-17's frontend step; until it lands they are reported candidates.

        +1 (2026-12-09): the list of tenant imports (F-33, #3140): ``GET /admin/platform/tenant-imports``. Consumed
        in the same change by ``listTenantImports`` (``api/endpoints/adminTenantImports.ts``) from the import list
        of the admin import page.

        +1 (2026-12-26): the water balance of a site (F-31, #3002): ``GET /t/{slug}/sites/{key}/water-balance``.
        Consumed in the same change by ``getSiteWaterBalance`` (``api/endpoints/waterBalance.ts``) from the water
        balance section of the site detail page.

        +1 (2026-12-26): taking a deferred watering reminder back (F-30, #3266): ``POST
        /t/{slug}/tasks/{key}/restore-deferral``. Consumed in the same change by ``restoreDeferral``
        (``api/endpoints/tasks.ts``) from the task queue.

        +1 (2026-12-29): the dosages of a planting run for its derived plan week (#3399/#3401): ``GET
        /t/{slug}/planting-runs/{key}/current-dosages``.
        Consumed in the same change by ``getRunCurrentDosages`` (``api/endpoints/plantingRuns.ts``).

        +1: ``POST /t/{tenant_slug}/planting-runs/{key}/phase-transitions/undo`` (#3420) — undo of a run's last phase
        change; consumed by ``undoRunTransition`` in ``src/frontend/src/api/endpoints/plantingRuns.ts``.

        +3 (2026-12-30): the caller's dashboards in a tenant (REQ-045 v2.0, #2502 F-22): ``GET /t/{slug}/dashboards``,
        ``GET …/dashboards/{key}`` and ``PATCH …/dashboards/{key}/views/{view_id}``. ``api/endpoints/dashboards.ts``
        consumes the list and the write in the same change; the read of one is for F-23's ``/dashboard/<d>/<v>``.

        +7 (2026-12-30): managing dashboards and views (REQ-045, #2502 F-23): ``POST /t/{slug}/dashboards``,
        ``PUT …/dashboards/order``, ``PATCH``/``DELETE …/dashboards/{key}``, ``POST …/dashboards/{key}/reset``,
        ``POST …/dashboards/{key}/views`` and ``DELETE …/dashboards/{key}/views/{view_id}``. Consumed in the same
        change by ``changeDashboards`` (``api/endpoints/dashboards.ts``).

        +1: ``GET /plant-instances/{plant_key}/phases/current/targets`` (#3477) - the catalogue targets of a plant's
        phase; consumed by ``getCurrentPhaseTargets`` in ``src/frontend/src/api/endpoints/phases.ts``.

        +2 (2026-12-31): the active emergency stops and their release (REQ-018 §1, #3471): ``GET /t/{slug}/
        emergency-stop`` and ``POST …/emergency-stop/lift``. Consumed in the same change by
        ``getEmergencyStopStatus`` and ``liftEmergencyStop`` (``api/endpoints/environment.ts``).

        +2 (2026-12-31): the reads of the care widgets (REQ-045, F-24): ``GET /t/{slug}/dashboard/tasks-due`` and
        ``GET …/dashboard/plants-overview``. Consumed in the same change by ``api/endpoints/dashboard.ts``.

        +1 (2026-12-31): ``GET /t/{slug}/plant-instances/{key}/timeline`` (REQ-055 §23.3, F-27). Consumed in the same
        change by ``listPlantTimeline`` in ``src/frontend/src/api/endpoints/plantTimeline.ts``.

        +1 (2026-12-31): ``POST /t/{slug}/plant-instances/{key}/timeline/backfill`` (REQ-055 §23.3, F-26). Consumed in
        the same change by ``previewTimelineBackfill`` and ``startTimelineBackfill`` (same file).

        +1 (2026-12-31): the read of the tank widget (REQ-009 §1.9, F-54): ``GET /t/{slug}/tanks/overview``. Consumed
        in the same change by ``getTankOverview`` (``api/endpoints/tanks.ts``).

        +3 (2026-12-31): a garden's own phase targets (REQ-003 §3a, F-58/F-59): ``GET /t/{slug}/species/{species_key}/
        phase-targets`` and ``PATCH …/phase-targets/phase``, consumed in the same change by
        ``src/frontend/src/api/endpoints/phaseTargets.ts``, and ``GET …/phase-targets/phase``, read by the E2E test of
        the journey (``tests/e2e/test_req003_phasensteuerung.py``).

        +3 (2026-12-31): the duplicated shared catalogue entries (F-55, #3393): ``GET /admin/catalogue-duplicates``,
        ``PATCH``/``DELETE …/{catalogue}/{key}``. Consumed in the same change by ``listCatalogueDuplicates``,
        ``renameCatalogueEntry`` and ``removeCatalogueDuplicate`` (``api/endpoints/catalogueDuplicates.ts``).

        +9 (2027-01-01): the plant profiles (REQ-055 §23.1, F-39): ``/t/{slug}/identities``, ``…/identities/
        slug-suggestions`` and the seven routes of ``…/plant-instances/{key}/identity``. Consumed from F-43 on, which
        builds the pages; until then the integration tests of the feature are their only callers.

        +1 (2027-01-01): the preview of a plant profile (REQ-055 §23.1, F-40): ``GET …/plant-instances/{key}/identity/
        preview``. Consumed from F-43 on, like the other routes of the profile.

        +1 (2027-01-01): the pictures of public plant profiles (REQ-055 §17.2, F-41): ``GET /public/media/{opaque}``.
        Its address is never built in the app: it comes in the answers of a public profile (F-42).

        +1 (2027-01-01): the shared care plans a refused garden import names (F-57, #3393): ``POST /admin/platform/
        tenant-imports/{import_key}/care-plans``. Consumed in the same change by ``generateImportCarePlans``
        (``api/endpoints/adminTenantImports.ts``) from the message on the import page.

        +7 (2027-01-01): the public page of a plant profile (REQ-055 §23.6, F-42). ``GET /public/plants/{address}`` and
        its ``…/report`` are called by ``PublicPlantPage`` and ``ProfileReportDialog``; the three routes of
        ``/admin/plant-profiles`` by ``PlantProfileModerationCard``. ``…/identity/share-link`` and ``…/identity/link/
        rotate`` are consumed from F-43 on.

        +2 (2027-01-01, F-42): ``GET /public/plants/{address}/{more}`` and ``/public/media/{opaque}/{more}`` refuse an
        address with more behind it, which the framework would redirect. Nobody is meant to call them.

        +3 (2027-01-02, F-43): ``GET …/identity/start``, ``GET …/identity/nudge`` and ``POST …/identity/nudge/dismiss``,
        all called by the tab "Profil" and the hint to it.

        +7 (2027-01-02, F-44): ``GET`` and ``PATCH …/timeline/events/{event_key}``, ``GET`` and ``PUT …/identity/
        policy``, ``POST …/identity/policy/reset``, ``GET …/identity/preview/events`` and ``GET /public/plants/
        {address}/events``. The interface calls them from the second half of F-44 on.

        +3 (2027-01-02, F-45): ``GET …/identity/views``, ``…/year-review`` and ``…/before-after``. The interface calls
        them from the second half of F-45 on.

        +6 (2027-01-02, F-46): ``GET /t/{slug}/social/providers``, ``…/connections`` and ``…/connections/{key}``,
        ``POST …/connections/{key}/pause`` and ``…/resume``, ``POST …/social/{provider}/disconnect``. The interface
        calls them from F-48 on.
        """
        app = checker.load_app(REPO_ROOT / "src" / "backend")
        assert len(checker.collect_operations(app)) == 986

    def test_it_reads_the_gate_from_the_factory_not_the_closure(self) -> None:
        """Every guard in ``app/common/auth.py`` returns a closure named ``_check``.

        Reading ``__name__`` would label eight different gates identically, which
        makes the Gate column of the report worthless precisely where it matters.
        """
        app = checker.load_app(REPO_ROOT / "src" / "backend")
        labels = {name for op in checker.collect_operations(app) for name in op.gate.split(", ")}

        assert "_check" not in labels
        # The three closure-produced gates. Reading ``__name__`` yields ``_check``
        # for all of them, which the name filter then drops — so the Gate column
        # would silently come out ``-`` on every permission-gated route while the
        # ``_check`` assertion above still held. These are the same expression the
        # rule is about.
        assert {"require_permission", "require_tenant_role", "require_admin_scope"} <= labels


class TestTheJoin:
    """Positive and negative control over one constructed run."""

    def test_a_route_with_a_consumer_counts_one(self, constructed: tuple[list, list]) -> None:
        operations, references = constructed
        joined = checker.find_consumers(operations, references)

        photos = [op for op in operations if op.path.endswith("/plants/{}/photos")]
        assert len(photos) == 2, "the mini app should mount GET and POST there"
        for operation in photos:
            assert len(joined[operation]) == 1, operation.describe()

    def test_a_route_without_a_consumer_counts_zero(self, constructed: tuple[list, list]) -> None:
        operations, references = constructed
        joined = checker.find_consumers(operations, references)

        species = next(op for op in operations if op.path == "/api/v1/species")
        assert joined[species] == []
        findings = checker.find_unconsumed(joined, [])
        assert [f.operation.describe() for f in findings] == ["GET /api/v1/species"]

    def test_a_two_segment_suffix_does_not_count(self) -> None:
        """The floor, asserted from the side that would make the join vacuous.

        Without it ``/{}/photos`` — which is a suffix of a dozen unrelated routes
        — would mark them all consumed, and the check would report a clean tree
        while looking at nothing.
        """
        assert not checker.matches("/api/v1/t/{}/plants/{}/photos", "/{}/photos")
        assert checker.matches("/api/v1/t/{}/plants/{}/photos", "/plants/{}/photos")

    def test_a_short_route_is_matched_by_its_whole_remainder(self) -> None:
        """``/species`` has one segment; the floor must not make it unmatchable."""
        assert checker.matches("/api/v1/species", "/species")
        assert checker.matches("/api/v1/species", "/api/v1/species")
        assert not checker.matches("/api/v1/species", "/cultivars")

    def test_a_reference_longer_than_the_route_does_not_count(self) -> None:
        """A sub-resource path must not mark its parent consumed."""
        assert not checker.matches("/api/v1/species", "/foo/bar/species")


class TestTheExemptionRegistry:
    """The registry must not be able to hide a route silently."""

    def test_the_shipped_registry_loads(self) -> None:
        """It ships empty, and an empty registry is still a valid one."""
        registry = REPO_ROOT / checker.DEFAULT_EXEMPTIONS
        assert registry.is_file()
        assert checker.load_exemptions(registry) == []

    def test_an_exemption_suppresses_its_finding(self, constructed: tuple[list, list], tmp_path: Path) -> None:
        operations, references = constructed
        joined = checker.find_consumers(operations, references)
        assert checker.find_unconsumed(joined, []), "precondition: there is a finding"

        registry = tmp_path / "exemptions.yaml"
        registry.write_text(
            "exemptions:\n"
            "  - method: GET\n"
            "    path: /api/v1/species\n"
            "    reason: consumed by an external catalogue importer\n",
            encoding="utf-8",
        )
        exemptions = checker.load_exemptions(registry)

        assert checker.find_unconsumed(joined, exemptions) == []
        assert checker.stale_exemptions(joined, exemptions) == []

    def test_an_exemption_without_a_reason_is_refused(self, tmp_path: Path) -> None:
        registry = tmp_path / "exemptions.yaml"
        registry.write_text(
            "exemptions:\n  - method: GET\n    path: /api/v1/species\n",
            encoding="utf-8",
        )
        with pytest.raises(checker.RouteConsumerCheckError, match="states no reason"):
            checker.load_exemptions(registry)

    def test_an_exemption_that_gained_a_consumer_is_stale(self, constructed: tuple[list, list], tmp_path: Path) -> None:
        """The half that keeps the registry from outliving the routes it excuses."""
        operations, references = constructed
        joined = checker.find_consumers(operations, references)

        registry = tmp_path / "exemptions.yaml"
        registry.write_text(
            "exemptions:\n"
            "  - method: GET\n"
            "    path: /api/v1/t/{tenant_slug}/plants/{key}/photos\n"
            "    reason: consumed by Home Assistant only\n"
            "  - method: GET\n"
            "    path: /api/v1/gone\n"
            "    reason: route was removed yesterday\n",
            encoding="utf-8",
        )
        exemptions = checker.load_exemptions(registry)

        stale = {(item.method, item.path) for item in checker.stale_exemptions(joined, exemptions)}
        assert stale == {
            ("GET", "/api/v1/t/{}/plants/{}/photos"),
            ("GET", "/api/v1/gone"),
        }


class TestTheExtraction:
    """The literal scan must pick up what the surfaces actually write."""

    def test_both_interpolation_dialects_normalise_alike(self) -> None:
        assert checker._normalise("/plants/${key}/photos") == "/plants/{}/photos"
        assert checker._normalise("/plants/{key}/photos") == "/plants/{}/photos"
        assert checker._normalise("/plants/x/photos?limit=5") == "/plants/x/photos"

    def test_a_non_path_literal_is_dropped(self) -> None:
        assert checker._normalise("plants") is None
        assert checker._normalise("/a path with spaces") is None
        assert checker._normalise("") is None

    def test_a_missing_surface_is_an_error_not_an_empty_scan(self, tmp_path: Path) -> None:
        """A surface that scans nothing would mark the whole tree unconsumed."""
        with pytest.raises(checker.RouteConsumerCheckError, match="not a directory"):
            checker.collect_references(tmp_path, (("ui", "does-not-exist", ("*.ts",)),))

    def test_the_endpoint_surface_is_resolved_by_the_sibling(self) -> None:
        """598 resolved calls — the operand figure #1478 names, reproduced here."""
        references = checker.collect_endpoint_references(REPO_ROOT / checker.DEFAULT_ENDPOINT_DIR)
        assert len(references) >= 500
        assert all(ref.path.startswith(checker.API_PREFIX) for ref in references)
        assert any(ref.path.startswith(checker.TENANT_PREFIX) for ref in references)
