"""Import of a garden plan: ``POST /sites/{key}/plan/import`` (REQ-053 GP-API-005, GP-FR-141/170/172, GP-NFR-051).

The file is the JSON backup of :mod:`app.domain.models.garden_plan_export`. This service turns it back into a
plan, and — the part that makes it safe to offer — treats the file as **untrusted input**: it was edited, it came
from another installation, or somebody built it to reach what the caller must not.

**Check order (SR-013, §22.1).** (1) authentication and the lead gate — the route; (2) tenant anchor: the site of
the path, a foreign one is a 404 before the file is read; (3) the caller's role (lead only, SR-010); (4) the
document: ``schema_version``, top-level keys, Pydantic; (5) references and limits; (6) the same geometry rules
as a batch; (7) the revision check, inside the transaction. A ``dry_run`` runs (1)-(6) and writes nothing.

**Keys are never taken from the file** (GP-NFR-051). Every location, garden object and slot is inserted under a
key the database assigns; the keys of the file only wire the file's own references together (a slot names its
bed, an object its parent area) through an import-local map. A reference that leaves the file is resolved against
the target site only, or dropped and reported (``dropped_references``): a key of another tenant is simply not
resolvable here, so it can be neither claimed nor probed.

**``replace``.** Writes the state it overwrites into ``garden_plan_audit`` first, in the same transaction
(SR-011), then deletes the site's locations and garden objects and inserts the file's. A bed with an active plant
is never deleted (V-09): without ``force`` the import refuses (409 ``import.not_empty``); with ``force`` those
beds, and the locations above them, stay and the file's structure is added next to them. ``force`` lifts that
condition and nothing else. ``merge`` only adds.

**Logs carry no user text** (GP-NFR-060): site key, mode, counts, durations and error codes.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any

import structlog
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError
from pydantic_core import ErrorDetails

from app.common.enums import GardenObjectType, SoilHazardRefusal, TenantRole
from app.common.exceptions import NotFoundError, PlanError, PlanValidationError
from app.common.types import SiteKey
from app.domain.calculators.geometry_calculator import area_m2, validate_geometry
from app.domain.engines.bed_soil_hazard_engine import soil_hazard_refusal_for_type
from app.domain.engines.frost_exposure_resolver import frost_exposed_from_risk
from app.domain.engines.garden_plan_engine import (
    ERROR_SLOT_OUTSIDE_BED,
    ERROR_SLOT_OVERLAP,
    overlapping_zones,
    slots_outside_bed,
)
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.plan_schema_migration import (
    SchemaMigrationError,
    UnreadableSchemaVersionError,
    migrate,
    readable_versions,
)
from app.domain.interfaces.garden_plan_repository import IGardenPlanRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.models.garden_object import GardenObject
from app.domain.models.garden_plan import (
    ERROR_ZONE_QUOTA,
    MAX_PLAN_OBJECTS_PER_SITE,
    MAX_PLAN_ZONES,
    MAX_SLOTS_PER_BATCH,
    MAX_SLOTS_PER_SITE,
    PlanBatchWrite,
    PlanSnapshotEntry,
)
from app.domain.models.garden_plan_export import (
    ExportGardenObject,
    ExportLocation,
    ExportPlanSettings,
    ExportSlot,
    ExportZone,
    GardenPlanExport,
    GardenPlanImportDocument,
)
from app.domain.models.garden_plan_import import (
    ALWAYS_DROPPED_FIELDS,
    IMPORT_TIME_BUDGET_SECONDS,
    MAX_IMPORT_NESTING,
    MAX_OFFSET_M,
    MAX_REPORTED,
    DroppedReference,
    DropReason,
    ImportCounts,
    ImportFinding,
    ImportMode,
    ImportTarget,
    PlanImportReport,
)
from app.domain.models.geometry import Geometry, parse_geometry
from app.domain.models.irrigation_zone import IrrigationZone
from app.domain.models.site import Location, SiteConditions, SitePlan, Slot, with_legacy_ec_method
from app.domain.services.adjacency_service import AdjacencyDispatch, request_adjacency_recompute
from app.domain.services.garden_plan_export_service import GardenPlanExportService
from app.domain.services.garden_plan_service import GardenPlanService
from app.domain.services.location_ownership import require_owned_site
from app.domain.services.location_photo_service import LocationPhotoDiscard, release_location_photos
from app.domain.services.site_service import place_in_tree

#: Fields of a stored bed a backup never holds (REQ-053 GP-FR-051, WP 8.18): a file naming one is refused.
_PHOTO_FIELDS: frozenset[str] = frozenset({"photo_refs", "cover_photo_ref"})

logger = structlog.get_logger()

ERROR_NOT_EMPTY = "import.not_empty"
ERROR_DUPLICATE_KEY = "import.duplicate_key"
ERROR_PARENT_CYCLE = "import.parent_cycle"
ERROR_TOO_DEEP = "import.too_deep"
ERROR_DUPLICATE_SLOT_ID = "import.duplicate_slot_id"
#: GP-FR-137 (#2544): a bed of the file is both a permanent crop and switched on - the pair the PATCH refuses
#: (``patch.rotation_exempt_and_enabled``). Reported, not normalised: the user decides which flag the file meant.
ERROR_ROTATION_EXEMPT_AND_ENABLED = "import.rotation_exempt_and_enabled"
ERROR_QUOTA = "plan.quota_exceeded"
_GEOMETRY_FIELDS = frozenset({"geometry", "boundary", "origin", "points", "width_m", "length_m", "radius_m"})
#: How much of a file's own key an error may echo back.
_KEY_ECHO = 64
_TEMP_PREFIX = "imp_"
_ZONE_TEMP = "imp_zone_"

#: Most snapshots one page of the list shows (each is counted from the stored plan, up to several megabytes).
MAX_SNAPSHOT_PAGE = 50

_LOCATION = "location"
_OBJECT = "garden_object"
_SLOT = "slot"
_ZONE = "irrigation_zone"


@dataclass
class _Prepared:
    """Everything the import decided before a byte is written."""

    findings: list[ImportFinding] = field(default_factory=list)
    dropped: list[DroppedReference] = field(default_factory=list)
    locations: dict[str, Location] = field(default_factory=dict)
    objects: dict[str, GardenObject] = field(default_factory=dict)
    #: temp key → the file's key, to report an error against the file.
    file_key: dict[str, str] = field(default_factory=dict)
    imported_locations: list[str] = field(default_factory=list)
    imported_objects: list[str] = field(default_factory=list)
    slots: list[tuple[str, Slot]] = field(default_factory=list)
    #: temp zone key → the zone to create; ``water_source_key`` holds the temp key of an imported ``water_source``.
    zones: dict[str, IrrigationZone] = field(default_factory=dict)
    #: file key of a zone → its temp key, for the beds that name it.
    zone_temp: dict[str, str] = field(default_factory=dict)
    delete_zones: list[str] = field(default_factory=list)
    deleted_zone_names: dict[str, str] = field(default_factory=dict)
    delete_locations: list[str] = field(default_factory=list)
    delete_objects: list[str] = field(default_factory=list)
    deleted_slot_count: int = 0
    deleted_photo_count: int = 0
    deleted_names: dict[str, str] = field(default_factory=dict)
    kept: int = 0
    boundary: Any = None
    boundary_changed: bool = False
    settings_written: bool = False
    snapshot_wanted: bool = False
    #: ``other_site`` / ``other_tenant``: a reference that is not in the file never resolves against the target site.
    file_only: bool = False
    #: A restore retires every zone of the site (the snapshot is the whole truth, also about "no zones").
    exact_zones: bool = False

    def add_finding(self, finding: ImportFinding) -> None:
        self.findings.append(finding)

    def add_findings(self, findings: Iterable[ImportFinding]) -> None:
        self.findings.extend(findings)

    def drop(self, reference: DroppedReference) -> None:
        self.dropped.append(reference)

    def add_slot(self, location: str, slot: Slot) -> None:
        self.slots.append((location, slot))


def _missing_reason(prepared: _Prepared) -> DropReason:
    """Why a reference to something that is not in the file is dropped: for a file that comes from elsewhere
    (``other_site`` / ``other_tenant``) it never resolves against the target, whatever the target holds."""
    return "outside_file" if prepared.file_only else "not_found"


def _imported_frost_exposed(item: ExportLocation, site_conditions: SiteConditions | None) -> bool | None:
    """The legacy ``frost_exposed`` a restored bed gets (#2512): the file's value when the item carries the key.

    The winter readers still read the boolean (WP 3.9), and the risk cannot stand in for it: ``normal`` is both a
    forced ``False`` (v0098) and "inherit". So a file written since #2512 is taken at its word, an explicit
    ``null`` included ("inherit from the site type"). A file written before has no key (``model_fields_set`` tells
    an absent key from a sent ``null``); its boolean is derived from the risk, as it was before #2512.
    """
    if "frost_exposed" in item.model_fields_set:
        return item.frost_exposed
    if site_conditions is None:
        return None
    return frost_exposed_from_risk(site_conditions.microclimate.frost_risk)


def _copied[TModel: BaseModel](model: TModel) -> TModel:
    return model.model_copy(deep=True)


def _dumped(model: BaseModel) -> dict[str, Any]:
    return model.model_dump(mode="json")


def _dumped_python(model: BaseModel) -> dict[str, Any]:
    """The fields of *model* by alias, as Python values - the input that rebuilds the same model."""
    return model.model_dump(by_alias=True)


def _is_temp(key: str) -> bool:
    return key.startswith(_TEMP_PREFIX)


def _value(mapping: dict[str, Any], name: str) -> Any:
    return mapping.get(name)


def _errors_of(error: PydanticValidationError) -> list[ErrorDetails]:
    return error.errors()


def _echo(key: object) -> str | None:
    return key[:_KEY_ECHO] if isinstance(key, str) else None


def _path(loc: tuple[int | str, ...]) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "document"


def _with_legacy_soil_profiles(document: dict[str, Any]) -> dict[str, Any]:
    """A backup or snapshot written before ``ec_method`` existed reads its conductivity as ``ec_method = unknown``.

    Refusing it would make every replace-import snapshot of such a bed unrestorable (WP 8.7, U-002); ``unknown`` is
    the honest state of an old value. The caller's document is not changed.
    """
    locations = document.get("locations")
    if not isinstance(locations, list):
        return document
    patched = [
        {**item, "soil_profile": with_legacy_ec_method(item["soil_profile"])}
        if isinstance(item, dict) and "soil_profile" in item
        else item
        for item in locations
    ]
    return {**document, "locations": patched}


class GardenPlanImportService:
    def __init__(
        self,
        site_repo: ISiteRepository,
        plan_repo: IGardenPlanRepository,
        plan_service: GardenPlanService,
        export_service: GardenPlanExportService,
        *,
        dispatch_adjacency: AdjacencyDispatch | None = None,
        photos: Callable[[], LocationPhotoDiscard] | None = None,
    ) -> None:
        self._sites = site_repo
        self._plan = plan_repo
        self._plans = plan_service
        self._export = export_service
        self._dispatch_adjacency = dispatch_adjacency
        # WP 8.18: the photos of the beds a ``replace`` (or a restore) deleted are discarded after the commit, like
        # those of every other bed delete. A provider, built only when a photo was released.
        self._photos = photos

    # ── the entry ─────────────────────────────────────────────────────────────

    def import_plan(
        self,
        site_key: SiteKey,
        *,
        tenant_key: str,
        user_key: str,
        role: TenantRole,
        mode: ImportMode,
        dry_run: bool,
        force: bool,
        confirm_site_name: str | None,
        document: dict[str, Any],
        target: ImportTarget = "same_site",
        offset_m: tuple[float, float] | None = None,
        exact_zones: bool = False,
    ) -> PlanImportReport:
        """Check the file and, unless ``dry_run``, write it. See the module docstring for the order.

        ``target`` and ``offset_m`` are GP-FR-172: the first narrows what a reference outside the file may resolve
        to, the second moves every geometry of a ``merge`` (422 ``import.offset_requires_merge`` otherwise).
        ``exact_zones`` is the restore's: see :meth:`restore_snapshot`.
        """
        started = perf_counter()
        site = require_owned_site(self._sites, site_key, tenant_key, "Site", site_key)  # (2) tenant anchor
        if not MembershipEngine.can_delete_resource(role):  # (3) lead only: a replace deletes (SR-010)
            raise PlanError(
                "import.forbidden", "Only a lead may import a garden plan.", status_code=403, field="request"
            )
        offset = _checked_offset(offset_m, mode)
        # GP-NFR-072: an older file is lifted to the current version first - the model below and every later reader
        # of the raw document (``_prepare``'s dropped couplings) see one shape.
        document = _current_document(document)
        parsed = self._read_document(document)  # (4)
        shift_findings: list[ImportFinding] = []
        if offset is not None:
            parsed, shift_findings = _shifted(parsed, offset)
        if mode == "replace" and not dry_run and (confirm_site_name or "").strip() != site.name.strip():
            raise PlanError(
                "import.site_name_mismatch",
                "Type the name of the site to confirm that its plan is replaced.",
                status_code=422,
                field="confirm_site_name",
            )

        revision = site.plan.plan_revision if site.plan is not None else 0
        prepared = self._prepare(
            site_key,
            site_plan=site.plan,
            parsed=parsed,
            raw=document,
            tenant_key=tenant_key,
            user_key=user_key,
            mode=mode,
            force=force,
            target=target,
            exact_zones=exact_zones,
        )
        prepared.findings[:0] = shift_findings
        report = self._report(prepared, mode=mode, dry_run=dry_run, target=target, offset_m=offset)
        if dry_run:
            logger.info("garden_plan.import_checked", site_key=site_key, mode=mode, errors=report.errors_total)
            return report
        if any(finding.code == ERROR_NOT_EMPTY for finding in prepared.findings):
            raise PlanError(
                ERROR_NOT_EMPTY,
                "Beds with active plants stand in this plan; remove the plants or import with force.",
                status_code=409,
                field="mode",
            )
        if prepared.findings:
            logger.warning(
                "garden_plan.import_refused",
                site_key=site_key,
                mode=mode,
                codes=sorted({finding.code for finding in prepared.findings}),
            )
            raise PlanValidationError(
                [
                    (None, finding.field, finding.code, {"key": finding.key} if finding.key else {})
                    for finding in prepared.findings[:MAX_REPORTED]
                ]
            )

        settings = parsed.plan if prepared.settings_written else None
        stored_north = site.plan.north_angle_deg if site.plan is not None else 0.0
        north_angle_deg = settings.north_angle_deg if settings is not None else stored_north
        write = self._build_write(
            site_key,
            tenant_key=tenant_key,
            user_key=user_key,
            revision=revision,
            mode=mode,
            prepared=prepared,
            parsed=parsed,
            started=started,
            north_angle_deg=north_angle_deg,
            north_turned=north_angle_deg != stored_north,
        )
        outcome = self._plan.apply_plan_batch(write)
        for temp_key in {temp for temp, _ in write.slot_inserts}:
            request_adjacency_recompute(self._dispatch_adjacency, outcome.key_map.get(temp_key, ""))
        logger.info(
            "garden_plan.import_applied",
            site_key=site_key,
            mode=mode,
            revision=outcome.plan_revision,
            locations=len(write.location_inserts),
            garden_objects=len(write.object_inserts),
            slots=len(write.slot_inserts),
            zones=len(write.zone_inserts),
            deleted=len(write.location_deletes) + len(write.object_deletes),
            duration_ms=round((perf_counter() - started) * 1000),
        )
        report.applied = True
        report.plan_revision = outcome.plan_revision
        report.snapshot_written = write.snapshot is not None
        report.released_photo_refs = list(outcome.released_photo_refs)
        return report

    async def release_photos(self, report: PlanImportReport, *, tenant_key: str) -> None:
        """After a committed import or restore: delete the released bed photos unless something else names them.

        The same after-commit step as the bed, batch and site deletes (WP 8.18): each photo goes through
        ``delete_if_unreferenced`` and its stored object only when no other record holds it; a failure is logged,
        the committed import still answers. A dry run and a ``merge`` release nothing.
        """
        await release_location_photos(self._photos, report.released_photo_refs, tenant_key=tenant_key)

    # ── GP-FR-148/170: the snapshots a replace left behind ────────────────────

    def list_snapshots(
        self, site_key: SiteKey, *, tenant_key: str, role: TenantRole, offset: int, limit: int
    ) -> list[PlanSnapshotEntry]:
        """The plans earlier ``replace`` imports overwrote, newest first - a lead's view (SR-010, 403 otherwise).

        The site is resolved through the tenant first, so a site of another tenant is a 404 before the role is
        looked at. The rows are bounded by ``limit``; the payload never leaves the server (R-26 keeps them a year).
        """
        require_owned_site(self._sites, site_key, tenant_key, "Site", site_key)
        _require_lead(role)
        # Each row is counted from the stored plan, so a page reads whole documents: the page is capped below the 200 of
        # the shared pagination.
        page = min(limit, MAX_SNAPSHOT_PAGE)
        return self._plan.list_import_snapshots(site_key, tenant_key=tenant_key, offset=offset, limit=page)

    def restore_snapshot(
        self,
        site_key: SiteKey,
        audit_key: str,
        *,
        tenant_key: str,
        user_key: str,
        role: TenantRole,
        dry_run: bool,
        force: bool,
        confirm_site_name: str | None,
    ) -> PlanImportReport:
        """Put the plan of a snapshot back: a ``replace`` whose file is the stored plan (GP-FR-148/170).

        Nothing new is trusted: the stored plan goes through the same checks as an uploaded file, and the
        ``replace`` writes the state it overwrites as a snapshot of its own first, so a restore can be restored.
        A snapshot row of another site or tenant is a 404, like an absent one. Zones are restored exactly: the
        zones of the site that the snapshot does not name are retired.
        """
        require_owned_site(self._sites, site_key, tenant_key, "Site", site_key)
        _require_lead(role)
        stored = self._plan.load_import_snapshot(site_key, audit_key, tenant_key=tenant_key)
        if stored is None:
            raise NotFoundError("PlanSnapshotEntry", audit_key)
        # A snapshot of an older schema_version: whether it names its zones is a question about the current shape.
        stored = _current_document(stored)
        return self.import_plan(
            site_key,
            tenant_key=tenant_key,
            user_key=user_key,
            role=role,
            mode="replace",
            dry_run=dry_run,
            force=force,
            confirm_site_name=confirm_site_name,
            document=stored,
            target="same_site",
            exact_zones="zones" in stored,
        )

    # ── (4) the document ──────────────────────────────────────────────────────

    @staticmethod
    def _read_document(document: dict[str, Any]) -> GardenPlanExport:
        """The top-level keys and the shape of a current-version document — refused as a whole, before any lookup."""
        unknown = sorted(set(document) - set(GardenPlanExport.model_fields))
        plan = document.get("plan")
        if isinstance(plan, dict):
            # #2545: the plan settings the same way - an ``underlay`` there (GP-FR-033) is never part of a backup
            # (GP-FR-140) and was dropped without a word by ``ExportPlanSettings`` (``extra="ignore"``).
            unknown += sorted(f"plan.{name}" for name in set(plan) - set(ExportPlanSettings.model_fields))
        locations = document.get("locations")
        if isinstance(locations, list):
            # WP 8.18 (#2643 item 7): the photos of a bed are never part of a backup either; a file that names some
            # was not written by the export, and a restored bed must not point at another garden's attachments.
            unknown += sorted(
                {
                    f"locations.{name}"
                    for location in locations
                    if isinstance(location, dict)
                    for name in _PHOTO_FIELDS & set(location)
                }
            )
        if unknown:
            # A newer file within schema_version "1" may carry parts this version cannot place (template
            # references, WP 7.x). Silently skipping them would restore a plan that quietly lacks half of itself.
            raise PlanError(
                "import.unknown_keys",
                "The file holds parts this version does not know; update Kamerplanter or export again.",
                status_code=422,
                field="document",
                keys=[name[:_KEY_ECHO] for name in unknown[:10]],
            )
        try:
            # The capped reading (#2542 W-1): an oversized list is refused here, before ``_prepare`` looks anything up.
            return GardenPlanImportDocument.model_validate(_with_legacy_soil_profiles(document))
        except PydanticValidationError as exc:
            findings = [_finding_of(error, document) for error in _errors_of(exc)]
            raise PlanValidationError(
                [
                    (None, finding.field, finding.code, {"key": finding.key} if finding.key else {})
                    for finding in findings[:MAX_REPORTED]
                ]
            ) from None

    # ── (5), (6) references, limits, geometry ─────────────────────────────────

    def _prepare(
        self,
        site_key: str,
        *,
        site_plan: SitePlan | None,
        parsed: GardenPlanExport,
        raw: dict[str, Any],
        tenant_key: str,
        user_key: str,
        mode: ImportMode,
        force: bool,
        target: ImportTarget = "same_site",
        exact_zones: bool = False,
    ) -> _Prepared:
        prepared = _Prepared(file_only=target != "same_site", exact_zones=exact_zones)
        existing_locations, existing_objects = self._plan.load_structure(site_key, tenant_key=tenant_key)
        stored = {loc.key: loc for loc in existing_locations if loc.key}
        self._plan_the_existing(
            prepared, stored, existing_objects, site_key, tenant_key=tenant_key, mode=mode, force=force
        )
        self._plan_the_zones(prepared, parsed.zones, site_key, tenant_key=tenant_key, mode=mode)
        index_of = self._index_locations(prepared, parsed.locations)
        flags = self._plan.bed_type_flags(sorted({loc.location_type_key for loc in parsed.locations}))
        zone_cache: dict[str, str | None] = {}
        substrate_cache: dict[str, bool] = {}
        # WP 7.9: the templates the file's beds were placed from - system ones and the target tenant's own.
        visible_templates = self._plans.visible_template_keys(
            sorted({loc.template_key for loc in parsed.locations if loc.template_key}), tenant_key=tenant_key
        )

        for position in self._parents_first(prepared, parsed.locations, index_of):
            self._add_location(
                prepared,
                parsed.locations[position],
                position,
                site_key=site_key,
                tenant_key=tenant_key,
                index_of=index_of,
                flags=flags,
                zone_cache=zone_cache,
                substrate_cache=substrate_cache,
                visible_templates=visible_templates,
            )
        for position, item in enumerate(parsed.garden_objects):
            self._add_object(prepared, item, position, site_key=site_key, user_key=user_key, index_of=index_of)
        self._add_zones(prepared, parsed, site_key=site_key, tenant_key=tenant_key)
        self._add_slots(prepared, parsed.slots)
        self._mark_always_dropped(prepared, raw)
        self._check_quotas(prepared, site_key, tenant_key=tenant_key, mode=mode)
        self._check_settings(prepared, site_plan, parsed, mode)
        self._check_geometry(prepared, site_key, tenant_key=tenant_key)
        return prepared

    def _plan_the_existing(
        self,
        prepared: _Prepared,
        stored: dict[str, Location],
        existing_objects: list[GardenObject],
        site_key: str,
        *,
        tenant_key: str,
        mode: ImportMode,
        force: bool,
    ) -> None:
        """What stays and what goes of the plan that is there now."""
        if mode == "merge":
            prepared.locations = {key: _copied(loc) for key, loc in stored.items()}
            prepared.objects = {obj.key: _copied(obj) for obj in existing_objects if obj.key}
            return
        planted = self._plan.locations_with_active_plants(sorted(stored), tenant_key=tenant_key)
        if planted and not force:
            prepared.add_finding(ImportFinding(field="mode", code=ERROR_NOT_EMPTY))
        keep: set[str] = set()
        for key in planted:  # V-09: a bed with a plant stays, and so does everything above it
            current: str | None = key
            while current and current in stored and current not in keep:
                keep.add(current)
                current = stored[current].parent_location_key
        prepared.kept = len(keep)
        prepared.locations = {key: _copied(stored[key]) for key in keep}
        prepared.delete_locations = sorted(set(stored) - keep)
        prepared.deleted_names = {key: stored[key].name for key in prepared.delete_locations}
        prepared.delete_objects = sorted(obj.key for obj in existing_objects if obj.key)
        prepared.deleted_photo_count = self._releasable_photo_count(
            [ref for key in prepared.delete_locations for ref in stored[key].photo_refs],
            prepared.delete_locations,
            tenant_key=tenant_key,
        )
        if prepared.delete_locations:
            prepared.deleted_slot_count = len(
                self._plan.load_active_slots(site_key, prepared.delete_locations, tenant_key=tenant_key)
            )
        prepared.snapshot_wanted = True

    def _releasable_photo_count(self, refs: list[str], location_keys: list[str], *, tenant_key: str) -> int:
        """#2715 item 4 (review F): the bed photos the commit's discard will actually delete.

        Not every ref of a deleted bed: :func:`release_location_photos` keeps a photo a kept bed, another bed or
        another carrier still names, and skips a stale ref without a record - the count asks the same rule
        (:meth:`LocationPhotoService.count_releasable`). Without the photo side nothing is discarded, so 0. Should
        the read fail, the distinct refs are reported - an overstatement is the safe direction for a warning.
        """
        if not refs or self._photos is None:
            return 0
        try:
            return self._photos().count_releasable(refs, tenant_key=tenant_key, location_keys=location_keys)
        except Exception as exc:  # noqa: BLE001 — a count must not refuse the import it describes
            logger.warning("garden_plan.import_photo_count_failed", error_type=type(exc).__name__)
            return len(set(refs))

    def _plan_the_zones(
        self, prepared: _Prepared, zones: list[ExportZone], site_key: str, *, tenant_key: str, mode: ImportMode
    ) -> None:
        """Name the file's zones (temp keys) and, for a ``replace`` that brings zones, retire the site's own.

        A zone of the file is always created new (GP-NFR-051); the beds name it through the file key. A
        ``replace`` whose file carries zones removes the zones of the site that cover no bed that stays (V-09),
        so restoring a backup into the site it came from does not leave the old zones next to the new ones. A
        file without zones (an older backup) removes none: its beds may still name a zone of the site.
        """
        for position, item in enumerate(zones):
            if item.key in prepared.zone_temp:
                prepared.add_finding(
                    ImportFinding(field=f"zones[{position}].key", code=ERROR_DUPLICATE_KEY, key=_echo(item.key))
                )
                continue
            prepared.zone_temp[item.key] = f"{_ZONE_TEMP}{position}"
        if mode != "replace" or not (zones or prepared.exact_zones):
            return
        staying = {key for key in prepared.locations if not _is_temp(key)}
        for row in self._plans.zone_rows(site_key, tenant_key=tenant_key):
            if staying.isdisjoint(row["location_keys"]):
                prepared.delete_zones.append(row["key"])
                prepared.deleted_zone_names[row["key"]] = str(row["name"])

    def _add_zones(self, prepared: _Prepared, parsed: GardenPlanExport, *, site_key: str, tenant_key: str) -> None:
        """Build the zones of the file once its objects exist: a water source is a ``water_source`` of the file."""
        object_temp: dict[str, str] = {}
        for object_position, garden_object_item in enumerate(parsed.garden_objects):
            object_temp.setdefault(garden_object_item.key, f"imp_obj_{object_position}")
        for position, item in enumerate(parsed.zones):
            temp = f"{_ZONE_TEMP}{position}"
            if prepared.zone_temp.get(item.key) != temp:
                continue
            source: str | None = None
            if item.water_source_key:
                candidate = object_temp.get(item.water_source_key)
                garden_object = prepared.objects.get(candidate or "")
                if garden_object is None or garden_object.object_type is not GardenObjectType.WATER_SOURCE:
                    prepared.drop(
                        DroppedReference(
                            entity=_ZONE,
                            key=item.key,
                            field="water_source_key",
                            reason=_missing_reason(prepared) if candidate is None else "not_found",
                        )
                    )
                else:
                    source = candidate
            try:
                zone = IrrigationZone(
                    tenant_key=tenant_key,
                    site_key=site_key,
                    name=item.name,
                    irrigation_type=item.irrigation_type,
                    water_source_key=source,
                    application_efficiency=item.application_efficiency,
                    flow_rate_l_per_min=item.flow_rate_l_per_min,
                    color=item.color,
                    schedule_hint=item.schedule_hint,
                )
            except PydanticValidationError as exc:
                prepared.add_findings(
                    ImportFinding(field=f"zones[{position}].{_path(e['loc'])}", code=_code_of(e), key=_echo(item.key))
                    for e in _errors_of(exc)
                )
                continue
            prepared.zones[temp] = zone
            prepared.file_key[temp] = item.key

    @staticmethod
    def _index_locations(prepared: _Prepared, locations: list[ExportLocation]) -> dict[str, int]:
        index_of: dict[str, int] = {}
        for position, item in enumerate(locations):
            if item.key in index_of:
                prepared.add_finding(
                    ImportFinding(field=f"locations[{position}].key", code=ERROR_DUPLICATE_KEY, key=_echo(item.key))
                )
                continue
            index_of[item.key] = position
        return index_of

    @staticmethod
    def _parents_first(prepared: _Prepared, locations: list[ExportLocation], index_of: dict[str, int]) -> list[int]:
        """File positions ordered so a location follows its parent; a parent cycle is reported and cut."""
        order: list[int] = []
        state: dict[int, int] = {}  # 1 on the way down, 2 done
        for start in range(len(locations)):
            if state.get(start) == 2 or index_of.get(locations[start].key) != start:
                continue
            chain: list[int] = []
            current: int | None = start
            while current is not None and state.get(current) is None:
                state[current] = 1
                chain.append(current)
                parent = locations[current].parent_location_key
                current = index_of.get(parent) if parent is not None else None
            if current is not None and state.get(current) == 1:
                prepared.add_finding(
                    ImportFinding(
                        field=f"locations[{current}].parent_location_key",
                        code=ERROR_PARENT_CYCLE,
                        key=_echo(locations[current].key),
                    )
                )
            for position in reversed(chain):
                state[position] = 2
                order.append(position)
        return order

    def _add_location(
        self,
        prepared: _Prepared,
        item: ExportLocation,
        position: int,
        *,
        site_key: str,
        tenant_key: str,
        index_of: dict[str, int],
        flags: dict[str, bool],
        zone_cache: dict[str, str | None],
        substrate_cache: dict[str, bool],
        visible_templates: set[str],
    ) -> None:
        temp = f"imp_loc_{position}"
        if item.rotation_exempt and item.rotation_enabled is True:
            prepared.add_finding(
                ImportFinding(
                    field=f"locations[{position}].rotation_enabled",
                    code=ERROR_ROTATION_EXEMPT_AND_ENABLED,
                    key=_echo(item.key),
                )
            )
        parent_key = self._resolve_parent(prepared, item, index_of)
        parent = prepared.locations.get(parent_key) if parent_key else None

        type_key = item.location_type_key
        if type_key and type_key not in flags:
            prepared.drop(
                DroppedReference(entity=_LOCATION, key=item.key, field="location_type_key", reason="not_found")
            )
            type_key = ""
        zone_key = item.irrigation_zone_key
        if zone_key and zone_key in prepared.zone_temp:
            zone_key = prepared.zone_temp[zone_key]  # a zone of the file: created by this import
        elif zone_key and prepared.file_only:
            prepared.drop(
                DroppedReference(entity=_LOCATION, key=item.key, field="irrigation_zone_key", reason="outside_file")
            )
            zone_key = None
        elif zone_key:
            if zone_key not in zone_cache:
                zone_cache[zone_key] = self._plan.irrigation_zone_site_key(zone_key, tenant_key=tenant_key)
            zone_site = zone_cache[zone_key]
            if zone_site != site_key or zone_key in prepared.delete_zones:
                reason = "not_found" if zone_site is None or zone_key in prepared.delete_zones else "not_in_site"
                prepared.drop(
                    DroppedReference(entity=_LOCATION, key=item.key, field="irrigation_zone_key", reason=reason)
                )
                zone_key = None
        template_key = item.template_key
        if template_key and template_key not in visible_templates:
            prepared.drop(DroppedReference(entity=_LOCATION, key=item.key, field="template_key", reason="not_found"))
            template_key = None
        soil = _copied(item.soil_profile) if item.soil_profile is not None else None
        if soil is not None:
            # Server-owned bookkeeping (#2706) is never taken from a file: the file's analysis instant and hand entries
            # describe observations this bed does not have. ``hand_values = None`` lets the first derivation classify
            # the imported values against the bed's own analyses (legacy rule).
            soil.last_analysis_at = None
            soil.hand_values = None
        site_conditions = _copied(item.site_conditions) if item.site_conditions is not None else None
        if soil is not None and soil.substrate_key:
            if soil.substrate_key not in substrate_cache:
                substrate_cache[soil.substrate_key] = self._plan.substrate_visible(
                    soil.substrate_key, tenant_key=tenant_key
                )
            if not substrate_cache[soil.substrate_key]:
                prepared.drop(
                    DroppedReference(
                        entity=_LOCATION, key=item.key, field="soil_profile.substrate_key", reason="not_found"
                    )
                )
                soil.substrate_key = None

        # A vessel carries no soil hazard, an area that is no bed only juglone (REQ-053 §11.3a Nr. 5, O3): the file
        # may not put another one there either. Each dropped hazard is reported with its key and the refusal
        # (v1.61, review N2); the rest of the location imports.
        soil_hazards = []
        for entry in item.soil_hazards:
            refusal = soil_hazard_refusal_for_type(type_key, is_bed=flags.get(type_key, False), hazard=entry.hazard)
            if refusal is None:
                soil_hazards.append(entry)
                continue
            prepared.drop(
                DroppedReference(
                    entity=_LOCATION,
                    key=item.key,
                    field=f"soil_hazards.{entry.hazard.value}",
                    reason="container" if refusal is SoilHazardRefusal.CONTAINER else "not_a_bed",
                )
            )

        fields: dict[str, Any] = {
            "name": item.name,
            "site_key": site_key,
            "parent_location_key": parent_key,
            "location_type_key": type_key,
            "description": item.description,
            "parcel_label": item.parcel_label,
            "notes": item.notes,
            "geometry": item.geometry,
            "area_m2": item.area_m2 if item.geometry is None else 0.0,
            "height_m": item.height_m,
            "bed_status": item.bed_status,
            "sun_exposure": item.sun_exposure,
            "soil_profile": soil,
            "site_conditions": site_conditions,
            "frost_exposed": _imported_frost_exposed(item, site_conditions),
            # Lead-only (REQ-037 Autorisierung); the import itself is lead-only (SR-010, ``import_plan`` step 3).
            "rain_exposed": item.rain_exposed,
            "irrigation_zone_key": zone_key,
            "template_key": template_key,
            "locked": item.locked,
            "z_order": item.z_order,
            "rotation_exempt": item.rotation_exempt,
            "rotation_enabled": item.rotation_enabled,
            "adjacency_factor": item.adjacency_factor,
            "lighting": item.lighting,
            "soil_hazards": soil_hazards,
        }
        if item.pitch_m is not None:
            fields["pitch_m"] = item.pitch_m
        try:
            location = Location(**fields)
        except PydanticValidationError as exc:
            prepared.add_findings(
                ImportFinding(field=f"locations[{position}].{_path(e['loc'])}", code=_code_of(e), key=_echo(item.key))
                for e in _errors_of(exc)
            )
            return
        place_in_tree(location, parent)
        if location.depth >= MAX_IMPORT_NESTING:
            prepared.add_finding(
                ImportFinding(
                    field=f"locations[{position}].parent_location_key", code=ERROR_TOO_DEEP, key=_echo(item.key)
                )
            )
        prepared.locations[temp] = location
        prepared.imported_locations.append(temp)
        prepared.file_key[temp] = item.key

    @staticmethod
    def _resolve_parent(
        prepared: _Prepared, item: ExportLocation | ExportGardenObject, index_of: dict[str, int]
    ) -> str | None:
        """The key a parent reference of the file becomes in the working set.

        A parent in the file is that location's temporary key. One that is not is looked up among the locations
        that **stay** in the target site (``merge``: all of them; ``replace``: the planted beds and their
        ancestors) - a key of another site or tenant is not among them and is dropped, reported, set to ``null``.
        """
        parent = item.parent_location_key
        if parent is None:
            return None
        position = index_of.get(parent)
        if position is not None:
            # A parent that could not be built has a finding already; here it is simply absent.
            temp = f"imp_loc_{position}"
            return temp if temp in prepared.locations else None
        if parent in prepared.locations and not _is_temp(parent) and not prepared.file_only:
            return parent
        entity = _LOCATION if isinstance(item, ExportLocation) else _OBJECT
        prepared.drop(
            DroppedReference(entity=entity, key=item.key, field="parent_location_key", reason=_missing_reason(prepared))
        )
        return None

    def _add_object(
        self,
        prepared: _Prepared,
        item: ExportGardenObject,
        position: int,
        *,
        site_key: str,
        user_key: str,
        index_of: dict[str, int],
    ) -> None:
        temp = f"imp_obj_{position}"
        parent_key = self._resolve_parent(prepared, item, index_of)
        try:
            garden_object = GardenObject(
                site_key=site_key,
                parent_location_key=parent_key,
                object_type=item.object_type,
                label=item.label,
                geometry=item.geometry,
                props=item.props.model_dump(mode="python"),
                off_site=item.off_site,
                locked=item.locked,
                z_order=item.z_order,
                notes=item.notes,
                created_by=user_key,
            )
        except PydanticValidationError as exc:
            prepared.add_findings(
                ImportFinding(
                    field=f"garden_objects[{position}].{_path(e['loc'])}", code=_code_of(e), key=_echo(item.key)
                )
                for e in _errors_of(exc)
            )
            return
        prepared.objects[temp] = garden_object
        prepared.imported_objects.append(temp)
        prepared.file_key[temp] = item.key

    def _add_slots(self, prepared: _Prepared, slots: list[ExportSlot]) -> None:
        by_file_key = {prepared.file_key[temp]: temp for temp in prepared.imported_locations}
        seen: set[tuple[str, str]] = set()
        for position, item in enumerate(slots):
            bed = by_file_key.get(item.location_key)
            if bed is None:
                prepared.drop(
                    DroppedReference(entity=_SLOT, key=item.key, field="location_key", reason=_missing_reason(prepared))
                )
                continue
            if (bed, item.slot_id) in seen:
                prepared.add_finding(
                    ImportFinding(field=f"slots[{position}].slot_id", code=ERROR_DUPLICATE_SLOT_ID, key=_echo(item.key))
                )
                continue
            seen.add((bed, item.slot_id))
            try:
                slot = Slot(
                    slot_id=item.slot_id,
                    location_key=bed,
                    slot_role=item.slot_role,
                    capacity_plants=item.capacity_plants,
                    geometry=item.geometry,
                    row_index=item.row_index,
                    sequence=item.sequence,
                    geometry_source=item.geometry_source,
                    container_volume_l=item.container_volume_l,
                    planned_spacing_cm=item.planned_spacing_cm,
                )
            except PydanticValidationError as exc:
                prepared.add_findings(
                    ImportFinding(field=f"slots[{position}].{_path(e['loc'])}", code=_code_of(e), key=_echo(item.key))
                    for e in _errors_of(exc)
                )
                continue
            prepared.add_slot(bed, slot)
            prepared.file_key[f"imp_slot_{len(prepared.slots) - 1}"] = item.key

    @staticmethod
    def _mark_always_dropped(prepared: _Prepared, raw: dict[str, Any]) -> None:
        """GP-FR-141: a coupling to a Home Assistant entity or an actuator is never carried over; say so."""
        for list_name, entity in (("locations", _LOCATION), ("garden_objects", _OBJECT), ("zones", _ZONE)):
            items = raw.get(list_name)
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                for name in ALWAYS_DROPPED_FIELDS:
                    value = _value(item, name)
                    # ``manual`` is what every zone without a Home Assistant source carries: nothing is lost.
                    if value is not None and not (name == "flow_rate_source" and value == "manual"):
                        key = _echo(_value(item, "key")) or ""
                        prepared.drop(DroppedReference(entity=entity, key=key, field=name, reason="always_dropped"))

    def _check_quotas(self, prepared: _Prepared, site_key: str, *, tenant_key: str, mode: ImportMode) -> None:
        """GP-NFR-017: ≤ 500 locations and garden objects per site, ≤ 8 000 slots, ≤ 2 000 per bed."""
        total = len(prepared.locations) + len(prepared.objects)
        if total > MAX_PLAN_OBJECTS_PER_SITE:
            prepared.add_finding(ImportFinding(field="locations", code=ERROR_QUOTA))
        per_bed: dict[str, int] = {}
        for bed, _ in prepared.slots:
            per_bed[bed] = per_bed.get(bed, 0) + 1
        for bed, count in per_bed.items():
            if count > MAX_SLOTS_PER_BATCH:
                prepared.add_finding(
                    ImportFinding(field="slots", code=ERROR_QUOTA, key=_echo(prepared.file_key.get(bed)))
                )
        if mode == "merge":
            standing = self._plan.count_active_slots(site_key, tenant_key=tenant_key)
        else:
            kept = [key for key in prepared.locations if not _is_temp(key)]
            standing = len(self._plan.load_active_slots(site_key, kept, tenant_key=tenant_key)) if kept else 0
        if standing + len(prepared.slots) > MAX_SLOTS_PER_SITE:
            prepared.add_finding(ImportFinding(field="slots", code=ERROR_QUOTA))
        # Zones: a file's zone is always new, so the site's total after the import is what stays plus what comes.
        # A ``merge`` run twice therefore doubles the zones (no stable identity in the file, no schema change) - the
        # cap is what stops that from growing without bound (the plan read would otherwise refuse the site).
        if prepared.zones:
            standing_zones = self._plans.count_zones(site_key, tenant_key=tenant_key) - len(prepared.delete_zones)
            if standing_zones + len(prepared.zones) > MAX_PLAN_ZONES:
                prepared.add_finding(ImportFinding(field="zones", code=ERROR_ZONE_QUOTA))

    @staticmethod
    def _check_settings(
        prepared: _Prepared, site_plan: SitePlan | None, parsed: GardenPlanExport, mode: ImportMode
    ) -> None:
        """The plan settings of the file replace the site's (``replace``) or fill a site that has none (``merge``)."""
        current = site_plan.boundary if site_plan is not None else None
        prepared.boundary = current
        document = parsed.plan
        if document is None:
            return
        takes = mode == "replace" or site_plan is None
        if not takes:
            return
        try:
            candidate = SitePlan(
                boundary=document.boundary,
                north_angle_deg=document.north_angle_deg,
                default_grid_m=document.default_grid_m,
                adjacency_factor=document.adjacency_factor,
            )
        except PydanticValidationError as exc:
            prepared.add_findings(
                ImportFinding(field=f"plan.{_path(e['loc'])}", code=_code_of(e)) for e in _errors_of(exc)
            )
            return
        if candidate.boundary is not None:
            for code in validate_geometry(candidate.boundary):
                prepared.add_finding(ImportFinding(field="plan.boundary", code=code))
            prepared.boundary = candidate.boundary
            prepared.boundary_changed = True
        prepared.settings_written = True

    def _check_geometry(self, prepared: _Prepared, site_key: str, *, tenant_key: str) -> None:
        """V-01…V-06, V-19 on the plan the import would leave, by the engine a batch uses."""
        findings = self._plans.check_imported_structure(
            site_key,
            tenant_key=tenant_key,
            locations=prepared.locations,
            objects=prepared.objects,
            imported_locations=prepared.imported_locations,
            imported_objects=prepared.imported_objects,
            boundary=prepared.boundary,
            boundary_changed=prepared.boundary_changed,
        )
        for index, name, code, extra in findings:
            if index is None:
                prepared.add_finding(ImportFinding(field="plan.boundary", code=code))
                continue
            if index < len(prepared.imported_locations):
                temp = prepared.imported_locations[index]
                path = f"locations[{temp.removeprefix('imp_loc_')}].{name}"
            else:
                temp = prepared.imported_objects[index - len(prepared.imported_locations)]
                path = f"garden_objects[{temp.removeprefix('imp_obj_')}].{name}"
            other = _value(extra, "key")
            prepared.add_finding(ImportFinding(field=path, code=code, key=_echo(prepared.file_key.get(temp) or other)))
        self._check_slot_geometry(prepared)

    @staticmethod
    def _check_slot_geometry(prepared: _Prepared) -> None:
        """V-04 and V-06 for the imported slots: inside their bed, zones not overlapping."""
        by_bed: dict[str, list[tuple[str, Any]]] = {}
        for number, (bed, slot) in enumerate(prepared.slots):
            if slot.geometry is not None:
                by_bed.setdefault(bed, []).append((f"imp_slot_{number}", slot.geometry))
        for bed, placed in by_bed.items():
            bed_geometry = prepared.locations[bed].geometry
            if bed_geometry is not None:
                for temp in slots_outside_bed(bed_geometry, placed):
                    prepared.add_finding(
                        ImportFinding(
                            field="slots", code=ERROR_SLOT_OUTSIDE_BED, key=_echo(prepared.file_key.get(temp))
                        )
                    )
            for first, _second in overlapping_zones(placed):
                prepared.add_finding(
                    ImportFinding(field="slots", code=ERROR_SLOT_OVERLAP, key=_echo(prepared.file_key.get(first)))
                )

    # ── the answer and the write ──────────────────────────────────────────────

    @staticmethod
    def _report(
        prepared: _Prepared,
        *,
        mode: str,
        dry_run: bool,
        target: ImportTarget = "same_site",
        offset_m: tuple[float, float] | None = None,
    ) -> PlanImportReport:
        return PlanImportReport(
            mode=mode,
            dry_run=dry_run,
            target=target,
            offset_m=offset_m,
            would_create=ImportCounts(
                locations=len(prepared.imported_locations),
                garden_objects=len(prepared.imported_objects),
                slots=len(prepared.slots),
                zones=len(prepared.zones),
            ),
            would_update=ImportCounts(plan_settings=1 if prepared.settings_written else 0),
            would_delete=ImportCounts(
                locations=len(prepared.delete_locations),
                garden_objects=len(prepared.delete_objects),
                slots=prepared.deleted_slot_count,
                zones=len(prepared.delete_zones),
                bed_photos=prepared.deleted_photo_count,
            ),
            kept_locations=prepared.kept,
            dropped_references=prepared.dropped[:MAX_REPORTED],
            dropped_references_total=len(prepared.dropped),
            errors=prepared.findings[:MAX_REPORTED],
            errors_total=len(prepared.findings),
        )

    def _build_write(
        self,
        site_key: str,
        *,
        tenant_key: str,
        user_key: str,
        revision: int,
        mode: ImportMode,
        prepared: _Prepared,
        parsed: GardenPlanExport,
        started: float,
        north_angle_deg: float,
        north_turned: bool,
    ) -> PlanBatchWrite:
        location_updates = _orient(prepared, north_angle_deg=north_angle_deg, north_turned=north_turned)
        inserts = sorted(
            prepared.imported_locations,
            key=lambda temp: (prepared.locations[temp].depth, prepared.imported_locations.index(temp)),
        )
        audit: list[dict[str, str]] = []
        for key in prepared.delete_locations:
            audit.append(
                {"op": "import_delete", "entity": _LOCATION, "key": key, "summary": prepared.deleted_names[key][:200]}
            )
        for key in prepared.delete_objects:
            audit.append({"op": "import_delete", "entity": _OBJECT, "key": key, "summary": ""})
        for key in prepared.delete_zones:
            audit.append(
                {"op": "import_delete", "entity": _ZONE, "key": key, "summary": prepared.deleted_zone_names[key][:200]}
            )
        summary = (
            f"{len(prepared.imported_locations)} locations, {len(prepared.imported_objects)} objects, "
            f"{len(prepared.slots)} slots, {len(prepared.zones)} zones"
        )
        audit.append({"op": f"import_{mode}", "entity": "site", "key": site_key, "summary": summary})
        snapshot: dict[str, Any] | None = None
        if prepared.snapshot_wanted:
            backup = self._export.export_json(site_key, tenant_key=tenant_key)
            snapshot = _dumped(backup)
        plan = parsed.plan if prepared.settings_written else None
        return PlanBatchWrite(
            site_key=site_key,
            tenant_key=tenant_key,
            editor_key=user_key,
            expected_revision=revision,
            basis_revision=revision,
            location_inserts=[(temp, prepared.locations[temp]) for temp in inserts],
            location_updates=location_updates,
            location_deletes=prepared.delete_locations,
            object_inserts=[(temp, prepared.objects[temp]) for temp in prepared.imported_objects],
            object_deletes=prepared.delete_objects,
            boundary=prepared.boundary if prepared.boundary_changed else None,
            north_angle_deg=plan.north_angle_deg if plan is not None else None,
            default_grid_m=plan.default_grid_m if plan is not None else None,
            adjacency_factor=plan.adjacency_factor if plan is not None else None,
            total_area_m2=area_m2(prepared.boundary) if prepared.boundary_changed else None,
            audit=audit,
            slot_inserts=prepared.slots,
            zone_inserts=list(prepared.zones.items()),
            zone_deletes=prepared.delete_zones,
            snapshot=snapshot,
            snapshot_summary=f"state before the replace import (revision {revision})",
            time_budget_seconds=max(IMPORT_TIME_BUDGET_SECONDS - (perf_counter() - started), 1.0),
        )


def _orient(prepared: _Prepared, *, north_angle_deg: float, north_turned: bool) -> list[tuple[str, dict[str, Any]]]:
    """GP-FR-017: the orientation the locations take on the plan the import leaves.

    An imported bed is inserted with it; a bed that stays (``merge``, or a planted bed of a ``replace``) gets it as
    an update only when the file's north angle turns its axis - the plan batch's rule. An aspect keeps its priority,
    a location without a long axis its stored value (:meth:`Location.orientation_on_plan`).
    """
    updates: list[tuple[str, dict[str, Any]]] = []
    for key, entry in list(prepared.locations.items()):
        if not north_turned and not _is_temp(key):
            continue
        location: Location = entry
        oriented = location.orientation_on_plan(north_angle_deg)
        if oriented == location.orientation:
            continue
        if _is_temp(key):
            prepared.locations[key] = Location(**{**_dumped_python(location), "orientation": oriented})
        else:
            updates.append((key, {"orientation": oriented.value if oriented is not None else None}))
    return updates


def _current_document(document: dict[str, Any]) -> dict[str, Any]:
    """``document`` at the current ``schema_version`` (GP-NFR-004/072), or the 422 that says why it cannot be."""
    version = document.get("schema_version")
    if version is None:
        raise PlanError(
            "import.schema_version_missing",
            "The file has no schema_version; it is not a garden-plan backup.",
            status_code=422,
            field="schema_version",
        )
    try:
        return migrate(document)
    except UnreadableSchemaVersionError:
        raise PlanError(
            "import.schema_version_unsupported",
            "This file has a schema version this installation cannot read.",
            status_code=422,
            field="schema_version",
            supported=readable_versions(),
            got=str(version)[:16],
        ) from None
    except SchemaMigrationError as exc:
        # The type only: a migrator's own exception may quote the file it tripped over.
        cause = exc.__cause__ if exc.__cause__ is not None else exc
        logger.warning(
            "garden_plan_import.migration_failed", schema_version=str(version)[:16], error_type=type(cause).__name__
        )
        raise PlanError(
            "import.schema_migration_failed",
            "This file has an older schema version and could not be converted; export it again if you can.",
            status_code=422,
            field="schema_version",
            got=str(version)[:16],
        ) from None


def _require_lead(role: TenantRole) -> None:
    if not MembershipEngine.can_delete_resource(role):
        raise PlanError("import.forbidden", "Only a lead may import a garden plan.", status_code=403, field="request")


def _checked_offset(offset_m: tuple[float, float] | None, mode: str) -> tuple[float, float] | None:
    """``offset_m`` of a ``merge`` (GP-FR-172): finite, within the plan frame; ``(0, 0)`` is no offset."""
    if offset_m is None:
        return None
    dx, dy = offset_m
    # ``<=`` is False for nan, and for inf it fails the bound: neither can reach the geometry validator (#2529).
    if not (abs(dx) <= MAX_OFFSET_M and abs(dy) <= MAX_OFFSET_M):
        raise PlanError(
            "import.offset_invalid",
            f"offset_m must be two finite numbers within {MAX_OFFSET_M:g} m.",
            status_code=422,
            field="offset_m",
        )
    if dx == 0 and dy == 0:
        return None
    if mode != "merge":
        raise PlanError(
            "import.offset_requires_merge",
            "offset_m moves what a merge adds; a replace restores the positions of the file.",
            status_code=422,
            field="offset_m",
        )
    return (dx, dy)


def _translated(geometry: Geometry, dx: float, dy: float) -> Geometry:
    """The geometry moved by ``(dx, dy)`` and validated again (V-01), so a shift out of the frame is refused."""
    data = _dumped(geometry)
    if "origin" in data:
        data["origin"] = (data["origin"][0] + dx, data["origin"][1] + dy)
    if "points" in data:
        data["points"] = tuple((x + dx, y + dy) for x, y in data["points"])
    return parse_geometry(data)


def _moved(geometry: Geometry | None, dx: float, dy: float) -> Geometry | None:
    """``geometry`` moved, or ``None`` when it has none or the move leaves the plan frame."""
    if geometry is None:
        return None
    try:
        return _translated(geometry, dx, dy)
    except PydanticValidationError:
        return None


def _shifted(parsed: GardenPlanExport, offset: tuple[float, float]) -> tuple[GardenPlanExport, list[ImportFinding]]:
    """A copy of the file with every plan-frame geometry moved by ``offset`` (slots stay: they sit in the bed frame)."""
    dx, dy = offset
    moved = _copied(parsed)
    location_moves = [_moved(location.geometry, dx, dy) for location in moved.locations]
    object_moves = [_moved(garden_object.geometry, dx, dy) for garden_object in moved.garden_objects]
    boundary = moved.plan.boundary if moved.plan is not None else None
    boundary_move = _moved(boundary, dx, dy)
    findings = [
        ImportFinding(field=f"locations[{position}].geometry", code="geometry.invalid", key=_echo(location.key))
        for position, (location, new) in enumerate(zip(moved.locations, location_moves, strict=True))
        if location.geometry is not None and new is None
    ]
    findings += [
        ImportFinding(field=f"garden_objects[{position}].geometry", code="geometry.invalid", key=_echo(item.key))
        for position, (item, new) in enumerate(zip(moved.garden_objects, object_moves, strict=True))
        if new is None
    ]
    if boundary is not None and boundary_move is None:
        findings = [*findings, ImportFinding(field="plan.boundary", code="geometry.invalid")]
    for location, new in zip(moved.locations, location_moves, strict=True):
        if new is not None:
            location.geometry = new
    for item, new in zip(moved.garden_objects, object_moves, strict=True):
        if new is not None:
            item.geometry = new
    if moved.plan is not None and boundary_move is not None:
        moved.plan.boundary = boundary_move
    return moved, findings


def _code_of(error: Any) -> str:
    parts = {str(part) for part in error["loc"]}
    return "geometry.invalid" if parts & _GEOMETRY_FIELDS else "validation.invalid"


#: The top-level lists whose length cap is the site quota (#2542 W-1): too many of them is the quota, not a bad value.
_QUOTA_LISTS = frozenset({"locations", "garden_objects", "slots"})


def _finding_of(error: Any, document: dict[str, Any]) -> ImportFinding:
    loc = tuple(error["loc"])
    key: str | None = None
    if len(loc) >= 2 and isinstance(loc[1], int) and isinstance(loc[0], str):
        items = document.get(loc[0])
        if isinstance(items, list) and loc[1] < len(items) and isinstance(items[loc[1]], dict):
            key = _echo(items[loc[1]].get("key"))
    if error["type"] == "too_long" and len(loc) == 1 and loc[0] in _QUOTA_LISTS:
        return ImportFinding(field=_path(loc), code=ERROR_QUOTA)
    if error["type"] == "too_long" and loc == ("zones",):
        # One case, one code (#2542): the schema cap reports an over-full zone list as _check_quotas does.
        return ImportFinding(field=_path(loc), code=ERROR_ZONE_QUOTA)
    return ImportFinding(field=_path(loc), code=_code_of(error), key=key)


__all__ = ["ERROR_NOT_EMPTY", "GardenPlanImportService"]
