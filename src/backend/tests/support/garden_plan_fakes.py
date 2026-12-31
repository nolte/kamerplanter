"""In-memory doubles of the garden-plan service's collaborators (REQ-053 WP 1.8).

``FakePlanRepo`` is a faithful stand-in for the transaction: it holds the structure, applies a write
set the way ``ArangoGardenPlanRepository.apply_plan_batch`` does (revision check first, then the
writes) and records what it was handed, so a test can assert both what the service decided and what
reached the repository at all. Shared by the unit tier and the API tier.
"""

from __future__ import annotations

from datetime import date, datetime

from app.common.exceptions import DuplicateError, PlanError, PlanRevisionConflictError, WriteConflictError
from app.domain.interfaces.garden_object_repository import IGardenObjectRepository
from app.domain.interfaces.garden_plan_repository import IGardenPlanRepository, PlanReadData
from app.domain.models.bed_list_export import BedAssignee, LocationTypeName
from app.domain.models.care_event import CareEvent
from app.domain.models.garden_object import GardenObject
from app.domain.models.garden_plan import (
    BedCounters,
    LocationOption,
    PlanAuditEntry,
    PlanAuditRecord,
    PlanBatchOutcome,
    PlanBatchWrite,
    PlanSnapshotEntry,
    PlantShortInfo,
    SlotBatchOutcome,
    SlotBatchWrite,
    SlotRuleBasis,
    SlotSpeciesHint,
    TaskCounter,
)
from app.domain.models.garden_plan_import import MAX_SNAPSHOTS_PER_SITE
from app.domain.models.irrigation_zone import IrrigationZone
from app.domain.models.site import Location, Site, SiteConditions, SitePlan, Slot, SunProfile
from app.domain.models.tent_hint import PlantPhotoperiod

TENANT = "ten_own"
OTHER_TENANT = "ten_other"
SITE = "site_1"
USER = "u_sabine"

_BOUNDARY = {"kind": "rect", "origin": [0, 0], "width_m": 10, "length_m": 10, "rotation_deg": 0}


def rect(x: float, y: float, w: float = 2, h: float = 1, rotation: float = 0) -> dict:
    return {"kind": "rect", "origin": [x, y], "width_m": w, "length_m": h, "rotation_deg": rotation}


def _merge_dropping_none(stored: dict, sent: dict) -> dict:
    """ArangoDB's ``merge=True, keep_none=False`` on plain dicts: objects merge key by key, ``None`` removes."""
    result = dict(stored)
    for key, value in sent.items():
        if value is None:
            result.pop(key, None)
        elif isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge_dropping_none(result[key], value)
        else:
            result[key] = value
    return result


class FakeSites:
    """The site reads the services need (``location_ownership``, location and slot lists), over a repo's documents.

    The sites are keyed by ``_key``; locations and slots are the ones of the :class:`FakePlanRepo` that
    adopted this object, so a test arranges the world in one place.
    """

    def __init__(self, *sites: Site) -> None:
        self.sites = {site.key: site for site in sites}
        self.repo: FakePlanRepo | None = None

    def get_site_by_key(self, key):
        return self.sites.get(key)

    def stored_owner(self, key):
        return self.sites[key].tenant_key if key in self.sites else None

    def stored_location_site(self, key):
        location = self.repo.locations.get(key) if self.repo is not None else None
        return location.site_key if location is not None else None

    def get_site_or_raise(self, key):
        from app.common.exceptions import NotFoundError

        site = self.sites.get(key)
        if site is None:
            raise NotFoundError("Site", key)
        return site

    def get_location_by_key(self, key):
        return self.repo.locations.get(key) if self.repo is not None else None

    def get_locations_by_keys(self, keys):
        return [
            self.repo.locations[key] for key in sorted(keys) if self.repo is not None and key in self.repo.locations
        ]

    def get_slot_by_key(self, key):
        if self.repo is None:
            return None
        return next((slot for slot in self.repo.slots if slot.key == key), None)

    def get_locations_by_site(self, site_key):
        return [loc for loc in (self.repo.locations.values() if self.repo else []) if loc.site_key == site_key]

    def get_location_tree(self, site_key, *, tenant_key):
        """The whole hierarchy of a site the tenant owns; a foreign site has no tree (the real read anchors on it)."""
        site = self.sites.get(site_key)
        if site is None or site.tenant_key != tenant_key:
            return []
        return self.get_locations_by_site(site_key)

    def get_slots_by_location(self, location_key):
        return [slot for slot in (self.repo.slots if self.repo else []) if slot.location_key == location_key]


class FakeObjects(IGardenObjectRepository):
    """Strict reads over the :class:`FakePlanRepo`'s objects: a foreign site's object is ``None``."""

    def __init__(self, repo: FakePlanRepo) -> None:
        self._repo = repo

    def _owned(self, garden_object: GardenObject, tenant_key: str) -> bool:
        site = self._repo._sites.get_site_by_key(garden_object.site_key)
        return bool(tenant_key) and site is not None and site.tenant_key == tenant_key

    def get_garden_objects_by_site(self, site_key, *, tenant_key, object_type=None, on_site_only=False):
        return [
            o
            for o in self._repo.objects.values()
            if o.site_key == site_key
            and self._owned(o, tenant_key)
            and (object_type is None or o.object_type is object_type)
            and not (on_site_only and o.off_site)
        ]

    def get_garden_object_by_key(self, key, *, tenant_key):
        found = self._repo.objects.get(key)
        return found if found is not None and self._owned(found, tenant_key) else None

    def get_garden_object_or_raise(self, key, *, tenant_key):
        from app.common.exceptions import NotFoundError

        found = self.get_garden_object_by_key(key, tenant_key=tenant_key)
        if found is None:
            raise NotFoundError("GardenObject", key)
        return found

    def create_garden_object(self, garden_object):  # pragma: no cover - the batch writes objects
        raise NotImplementedError

    def update_garden_object(self, key, garden_object):  # pragma: no cover
        raise NotImplementedError

    def delete_garden_object(self, key):  # pragma: no cover
        raise NotImplementedError


class FakePlanRepo(IGardenPlanRepository):
    def __init__(self, sites: FakeSites) -> None:
        self._sites = sites
        self.locations: dict[str, Location] = {}
        self.objects: dict[str, GardenObject] = {}
        self.slots: list[Slot] = []
        self.plants: list[PlantShortInfo] = []
        #: GP-API-001 ``as_of`` (#2901): every plant with its stay ``(plant, planted_on, removed_on)``; ``plants``
        #: stays the "standing now" list the read without ``as_of`` returns.
        self.plant_stays: list[tuple[PlantShortInfo, date, date | None]] = []
        #: The ``as_of`` of every ``load_read_model`` read (``None`` = today's plants).
        self.read_as_of: list[date | None] = []
        self.bed_types = {"bed": True, "raised_bed": True, "greenhouse": False}
        #: ``supports_layout`` per type (W-016.1): every bed type plus tent and shelf.
        self.layout_types = {"bed": True, "raised_bed": True, "greenhouse": False, "tent": True, "shelf": True}
        #: The plants of a location with the photoperiod of their phase (W-016.6), by location key.
        self.photoperiods: dict[str, list[PlantPhotoperiod]] = {}
        #: The location keys of every ``load_location_photoperiods`` read.
        self.photoperiod_reads: list[str] = []
        self.active_plants = 0
        #: Locations in which a plant stands (the import's V-09 set); ``active_plants`` stays the delete-check count.
        self.planted: set[str] = set()
        self.snapshots: list[dict] = []
        #: ``(tenant_key, site_key, audit_key, snapshot)`` - what the ``import_snapshot`` rows would be (WP 7.19).
        self.snapshot_rows: list[tuple[str, str, str, dict]] = []
        self.applied: list[PlanBatchWrite] = []
        self.audit: list[PlanAuditEntry] = []
        #: The ``garden_plan_audit`` rows a soil edit wrote for a changed ``substrate_replaced_on`` (D-S3), as
        #: ``write_soil_profile_edit`` builds them.
        self.audit_rows: list[PlanAuditRecord] = []
        self.editor_name: str | None = "Sabine"
        self.task_counters: dict[str, TaskCounter] = {}
        self.object_task_counters: dict[str, TaskCounter] = {}
        self.counters: dict[str, BedCounters] = {}
        self.care_events: list[CareEvent] = []
        #: Newest watering per bed (WP 7.3), what ``load_read_model`` hands the plan with the task counters.
        self.last_watered: dict[str, datetime] = {}
        #: First reserved day per slot key (GP-FR-074), what ``load_read_model`` hands the plan with the plants.
        self.slot_planned_from: dict[str, date] = {}
        self.zones: dict[str, tuple[str, str]] = {"zone_1": (TENANT, SITE)}
        #: What the import wrote (WP 7.2): the zones it created by their new key, and the zone keys it deleted.
        self.imported_zones: dict[str, IrrigationZone] = {}
        self.deleted_zones: list[str] = []
        self.substrates: dict[str, str] = {"sub_global": "", "sub_own": TENANT, "sub_foreign": OTHER_TENANT}
        self.reserved: set[str] = set()
        self.field_updates: list[tuple[str, dict]] = []
        self.slot_writes: list[SlotBatchWrite] = []
        self.slot_field_updates: list[tuple[str, dict]] = []
        self.species_hints: list[SlotSpeciesHint] = []
        #: the ``slot_keys`` of every ``load_active_slots`` read (``None`` = the whole bed)
        self.active_slot_reads: list[list[str] | None] = []
        #: ``slot_rules_revision`` per bed key, what ``load_slot_rule_basis`` answers (#2773); absent reads as 0.
        self.slot_rules_revisions: dict[str, int] = {}
        #: The bed list download (WP 8.25): type names, zone names (per ``zones``) and assignments by tenant.
        self.type_names: dict[str, LocationTypeName] = {
            "bed": LocationTypeName("Beet", "Bed"),
            "raised_bed": LocationTypeName("Hochbeet", "Raised bed"),
        }
        self.zone_names: dict[str, str] = {"zone_1": "Tropf Ost"}
        #: ``(tenant_key, assignee)`` - what ``location_assignments`` joined to its membership would read.
        self.assignees: list[tuple[str, BedAssignee]] = []
        #: The ``location_keys`` of every ``location_assignees`` read (an export without opt-in must make none).
        self.assignee_reads: list[list[str]] = []
        #: Which of the download's other reads ran (WP 8.25 review: only what a selected column needs).
        self.label_reads: list[str] = []
        self._next = 100
        self._next_snapshot = 0
        sites.repo = self

    # reads ---------------------------------------------------------------
    def load_structure(self, site_key, *, tenant_key):
        site = self._sites.get_site_by_key(site_key)
        if site is None or site.tenant_key != tenant_key:
            return [], []
        return list(self.locations.values()), list(self.objects.values())

    def load_read_model(
        self, site_key, *, tenant_key, include_plants, include_tasks, skip_unreadable_slots=True, as_of=None
    ):
        locations, objects = self.load_structure(site_key, tenant_key=tenant_key)
        self.read_as_of.append(as_of)
        if as_of is None:
            plants = list(self.plants)
        else:
            # The repository's window, ``planted_on <= as_of < removed_on``, and no phase (today's is not that day's).
            plants = [
                plant.model_copy(update={"phase_key": None})
                for plant, planted_on, removed_on in self.plant_stays
                if planted_on <= as_of and (removed_on is None or as_of < removed_on)
            ]
        return PlanReadData(
            locations=locations,
            garden_objects=objects,
            slots=list(self.slots),
            plants=plants if include_plants else [],
            task_counters=dict(self.task_counters) if include_tasks else {},
            object_task_counters=dict(self.object_task_counters) if include_tasks else {},
            last_watered=dict(self.last_watered) if include_tasks else {},
            plan_updated_by_name=self.editor_name,
            slot_planned_from=dict(self.slot_planned_from) if include_plants else {},
        )

    def load_slot_rule_basis(self, site_key, location_keys, *, tenant_key, include_archived=False):
        """The fake's basis (#2773): its locations of the keys, their slots and ``slot_rules_revisions`` (default 0)."""
        site = self._sites.get_site_by_key(site_key)
        if site is None or site.tenant_key != tenant_key:
            return SlotRuleBasis(locations={}, revisions={}, slots=[])
        locations = {
            key: location
            for key, location in self.locations.items()
            if key in location_keys and location.site_key == site_key
        }
        return SlotRuleBasis(
            locations=locations,
            revisions={key: self.slot_rules_revisions.get(key, 0) for key in locations},
            slots=self.load_active_slots(
                site_key, list(locations), tenant_key=tenant_key, include_archived=include_archived
            ),
        )

    def load_active_slots(self, site_key, location_keys, *, tenant_key, include_archived=False, slot_keys=None):
        site = self._sites.get_site_by_key(site_key)
        if site is None or site.tenant_key != tenant_key:
            return []
        self.active_slot_reads.append(None if slot_keys is None else sorted(slot_keys))
        return [
            slot
            for slot in self.slots
            if slot.location_key in location_keys
            and (include_archived or slot.archived_at is None)
            and (slot_keys is None or slot.key in slot_keys)
        ]

    def load_slot_species_hints(self, location_key, *, tenant_key):
        location = self.locations.get(location_key)
        site = self._sites.get_site_by_key(location.site_key) if location is not None else None
        if site is None or not tenant_key or site.tenant_key != tenant_key:
            return []
        in_bed = {slot.key for slot in self.slots if slot.location_key == location_key and slot.archived_at is None}
        return [hint for hint in self.species_hints if hint.slot_key in in_bed]

    def bed_type_flags(self, location_type_keys):
        return {key: self.bed_types[key] for key in location_type_keys if key in self.bed_types}

    def layout_type_flags(self, location_type_keys):
        return {key: self.layout_types[key] for key in location_type_keys if key in self.layout_types}

    def area_type_keys(self):
        return sorted(key for key, layout in self.layout_types.items() if not layout)

    def bed_type_keys(self):
        return sorted(key for key, is_bed in self.bed_types.items() if is_bed)

    def list_location_options(self, *, tenant_key, offset, limit, is_bed=None, top_level_only=False):
        if not tenant_key:
            raise ValueError("list_location_options needs a tenant_key")
        options = []
        for key, location in self.locations.items():
            site = self._sites.get_site_by_key(location.site_key)
            if site is None or site.tenant_key != tenant_key:
                continue
            if is_bed is not None and self.bed_types.get(location.location_type_key or "", False) is not is_bed:
                continue
            if top_level_only and location.parent_location_key:
                continue
            options.append(
                LocationOption(
                    key=key,
                    name=location.name,
                    site_key=location.site_key,
                    parent_location_key=location.parent_location_key or None,
                    area_m2=location.area_m2,
                )
            )
        options.sort(key=lambda option: (option.name, option.key))
        return options[offset : offset + limit]

    def load_location_photoperiods(self, location_key, *, tenant_key):
        self.photoperiod_reads.append(location_key)
        location = self.locations.get(location_key)
        site = self._sites.get_site_by_key(location.site_key) if location is not None else None
        if site is None or not tenant_key or site.tenant_key != tenant_key:
            return []
        return list(self.photoperiods.get(location_key, []))

    def location_type_names(self, location_type_keys):
        self.label_reads.append("type_names")
        return {key: self.type_names[key] for key in location_type_keys if key in self.type_names}

    def irrigation_zone_names(self, site_key, *, tenant_key):
        self.label_reads.append("zone_names")
        return {
            key: name
            for key, name in self.zone_names.items()
            if self.zones.get(key, ("", ""))[0] == tenant_key and self.zones[key][1] == site_key
        }

    def location_assignees(self, location_keys, *, tenant_key):
        self.assignee_reads.append(sorted(location_keys))
        return [row for owner, row in self.assignees if owner == tenant_key and row.location_key in location_keys]

    def count_active_plants(self, location_keys, *, tenant_key):
        return self.active_plants

    def locations_with_active_plants(self, location_keys, *, tenant_key):
        return {key for key in location_keys if key in self.planted}

    def list_audit(self, site_key, *, tenant_key, offset, limit):
        return self.audit[offset : offset + limit]

    def list_import_snapshots(self, site_key, *, tenant_key, offset, limit):
        rows = [row for row in reversed(self.snapshot_rows) if row[0] == tenant_key and row[1] == site_key][
            offset : offset + limit
        ]
        return [
            PlanSnapshotEntry(
                audit_key=audit_key,
                revision=1,
                at=datetime.fromisoformat("2026-10-17T09:00:00+00:00"),
                summary="state before the replace import (revision 1)",
                changed_by_name=self.editor_name,
                locations=len(snapshot.get("locations", [])),
                garden_objects=len(snapshot.get("garden_objects", [])),
                slots=len(snapshot.get("slots", [])),
                zones=len(snapshot.get("zones", [])),
            )
            for _tenant, _site, audit_key, snapshot in rows
        ]

    def load_import_snapshot(self, site_key, audit_key, *, tenant_key):
        for tenant, site, key, snapshot in self.snapshot_rows:
            if (tenant, site, key) == (tenant_key, site_key, audit_key):
                return snapshot
        return None

    def purge_audit_before(self, cutoff, *, batch):
        due = [entry for entry in self.audit if entry.at < cutoff][:batch]
        self.audit = [entry for entry in self.audit if entry not in due]
        return len(due)

    # the transaction ---------------------------------------------------
    def apply_plan_batch(self, write: PlanBatchWrite) -> PlanBatchOutcome:
        site = self._sites.sites[write.site_key]
        revision = site.plan.plan_revision if site.plan else 0
        if revision != write.expected_revision or revision != write.basis_revision:
            raise PlanRevisionConflictError(
                current_revision=revision, changed_by=self.editor_name, changed_at="2026-10-17T09:00:00+00:00"
            )
        for key, expected in write.status_from.items():
            if self.locations[key].bed_status.value != expected:
                raise PlanError("bed_status.changed", "The bed status was changed.", status_code=409, current="x")
        self.applied.append(write)
        key_map: dict[str, str] = {}
        self.deleted_zones.extend(write.zone_deletes)
        for temp, zone in write.zone_inserts:
            self._next += 1
            key_map[temp] = f"zone_{self._next}"
            self.imported_zones[key_map[temp]] = zone.model_copy(update={"key": key_map[temp]})
        for temp, location in write.location_inserts:
            self._next += 1
            key_map[temp] = f"loc_{self._next}"
            parent = key_map.get(location.parent_location_key or "", location.parent_location_key)
            self.locations[key_map[temp]] = location.model_copy(
                update={
                    "key": key_map[temp],
                    "parent_location_key": parent,
                    "irrigation_zone_key": key_map.get(
                        location.irrigation_zone_key or "", location.irrigation_zone_key
                    ),
                }
            )
        for key, fields in write.location_updates:
            self.locations[key] = Location(**{**self.locations[key].model_dump(by_alias=True), **fields})
        for key, sun_profile in write.location_sun_profiles:
            # The sub-path write of the repository: the rest of ``site_conditions`` is the value stored *now*.
            stored = self.locations[key]
            conditions = (stored.site_conditions or SiteConditions()).model_copy(
                update={"sun_profile": SunProfile(**sun_profile)}
            )
            self.locations[key] = stored.model_copy(update={"site_conditions": conditions})
        self.care_events.extend(write.care_events)
        released: list[str] = []
        for key in write.location_deletes:
            gone = self.locations.pop(key, None)
            # WP 8.18: the repository reads the deleted beds' photos inside the transaction and reports them.
            released.extend(gone.photo_refs if gone is not None else [])
            self.slots = [slot for slot in self.slots if slot.location_key != key]
        for temp, slot in write.slot_inserts:
            self._next += 1
            self.slots.append(
                slot.model_copy(update={"key": f"slot_{self._next}", "location_key": key_map.get(temp, temp)})
            )
        if write.snapshot is not None:
            self.snapshots.append(write.snapshot)
            self.snapshot_rows.append((write.tenant_key, write.site_key, f"snap_{self._next_snapshot}", write.snapshot))
            self._next_snapshot += 1
            # GP-NFR-055 (#2542): the site's oldest rows beyond the cap go, in the same write.
            own = [row for row in self.snapshot_rows if row[:2] == (write.tenant_key, write.site_key)]
            stale = {id(row) for row in own[: max(0, len(own) - MAX_SNAPSHOTS_PER_SITE)]}
            self.snapshot_rows = [row for row in self.snapshot_rows if id(row) not in stale]
        for temp, garden_object in write.object_inserts:
            self._next += 1
            key_map[temp] = f"go_{self._next}"
            self.objects[key_map[temp]] = garden_object.model_copy(update={"key": key_map[temp]})
        for key, fields in write.object_updates:
            self.objects[key] = GardenObject(**{**self.objects[key].model_dump(by_alias=True), **fields})
        for key in write.object_deletes:
            self.objects.pop(key, None)
        plan = site.plan or SitePlan()
        plan.plan_revision = revision + 1
        if write.boundary is not None:
            plan.boundary = write.boundary
        if write.default_grid_m is not None:  # as ``_write_site``: the batch's grid, or the type default of a new plan
            plan.default_grid_m = write.default_grid_m
        site.plan = plan
        return PlanBatchOutcome(plan_revision=revision + 1, key_map=key_map, released_photo_refs=tuple(released))

    # single resources (WP 1.9) -------------------------------------------
    def load_bed_counters(self, location_keys, *, tenant_key):
        self.label_reads.append("counters")
        return {key: self.counters[key] for key in location_keys if key in self.counters}

    def count_active_slots(self, site_key, *, tenant_key):
        site = self._sites.get_site_by_key(site_key)
        if site is None or site.tenant_key != tenant_key:
            return 0
        in_site = {key for key, loc in self.locations.items() if loc.site_key == site_key}
        return sum(1 for slot in self.slots if slot.location_key in in_site and slot.archived_at is None)

    def update_location_fields(self, location_key, fields, *, soil=None):
        self.field_updates.append((location_key, dict(fields)))
        location = self.locations[location_key]
        merged = {**location.model_dump(by_alias=True), **fields}
        if soil is not None:  # the repository's soil edit (#2706) for a bed without analyses
            self._audit_substrate_change(location, soil)
            merged["soil_profile"] = _soil_edit(location, soil)
        if fields.get("site_conditions") is not None:  # the sent parts merged into the stored value (#2569)
            stored = location.site_conditions.model_dump(mode="json") if location.site_conditions else {}
            merged["site_conditions"] = _merge_dropping_none(stored, fields["site_conditions"])
        self.locations[location_key] = Location(**{k: v for k, v in merged.items() if v is not None})

    def _audit_substrate_change(self, location, soil):  # type: ignore[no-untyped-def]
        """What ``care_event_repository._audit_substrate_change`` writes (D-S3), with the same pure decision."""
        from datetime import UTC, datetime

        from app.domain.models.bed_soil_hazard import AUDIT_ENTITY_SUBSTRATE_REPLACED_ON, substrate_replaced_on_change

        stored = location.soil_profile.model_dump(mode="json") if location.soil_profile else None
        summary = substrate_replaced_on_change(stored, soil.profile)
        if summary is None:
            return
        if not soil.user_key:
            from app.common.exceptions import ForbiddenError

            raise ForbiddenError("Changing the substrate renewal day needs a known account.")
        site = self._sites.get_site_by_key(location.site_key)
        self.audit_rows.append(
            PlanAuditRecord(
                tenant_key=soil.tenant_key,
                site_key=location.site_key,
                revision=site.plan.plan_revision if site is not None and site.plan is not None else 0,
                user_key=soil.user_key,
                op="update",
                entity=AUDIT_ENTITY_SUBSTRATE_REPLACED_ON,
                key=location.key or "",
                summary=summary,
                at=datetime.now(UTC),
            )
        )

    def set_site_underlay(self, site_key, *, tenant_key, underlay):
        site = self._sites.get_site_by_key(site_key)
        if site is None or site.tenant_key != tenant_key or site.plan is None:
            return False, None
        previous = site.plan.underlay.attachment_key if site.plan.underlay is not None else None
        site.plan = site.plan.model_copy(update={"underlay": underlay})
        return True, previous

    def update_slot_fields(self, slot_key, fields, *, read, slot_rules):
        self.slot_field_updates.append((slot_key, dict(fields)))
        #: The slot the last field write is conditional on (#2727).
        self.slot_field_update_read = read
        #: The bed fence the last field write took (#2773), ``None`` when no bed-level rule ran.
        self.slot_field_update_fence = slot_rules
        self.slots = [
            Slot(**{**slot.model_dump(by_alias=True), **fields}) if slot.key == slot_key else slot
            for slot in self.slots
        ]

    def irrigation_zone_site_key(self, zone_key, *, tenant_key):
        zone = self.zones.get(zone_key)
        return zone[1] if zone is not None and zone[0] == tenant_key else None

    def substrate_visible(self, substrate_key, *, tenant_key):
        return substrate_key in self.substrates and self.substrates[substrate_key] in ("", tenant_key)

    def reserved_among(self, candidates, *, tenant_key):
        return {key for key in candidates if key in self.reserved}

    def replace_slots(self, write: SlotBatchWrite) -> SlotBatchOutcome:
        self.slot_writes.append(write)
        by_key = {slot.key: slot for slot in self.slots}
        for key in write.delete_keys:
            slot = by_key.get(key)
            if slot is None or slot.currently_occupied or key in self.reserved:
                raise WriteConflictError("slots", "a slot to replace was occupied or reserved concurrently")
        remaining = [slot for slot in self.slots if slot.key not in set(write.delete_keys)]
        taken = {slot.slot_id for slot in remaining if slot.location_key == write.location_key}
        created: list[str] = []
        for slot in write.inserts:
            if slot.slot_id in taken:
                raise DuplicateError("Slot", "slot_id", slot.slot_id)
            taken.add(slot.slot_id)
            self._next += 1
            key = f"slot_{self._next}"
            created.append(key)
            remaining.append(slot.model_copy(update={"key": key, "location_key": write.location_key}))
        self.slots = remaining
        return SlotBatchOutcome(created_keys=created, deleted_count=len(write.delete_keys))


def make_site(*, boundary: bool = True, revision: int = 5, tenant: str = TENANT) -> Site:
    plan = (
        SitePlan(boundary=_BOUNDARY if boundary else None, plan_revision=revision) if (boundary or revision) else None
    )
    return Site(_key=SITE, tenant_key=tenant, name="Garten", type="outdoor", plan=plan)


def make_location(key: str, name: str = "Bed", geometry: dict | None = None, **kwargs) -> Location:
    return Location(
        _key=key,
        name=name,
        site_key=SITE,
        area_m2=0.0,
        location_type_key=kwargs.pop("location_type_key", "bed"),
        geometry=geometry,
        **kwargs,
    )


def _soil_edit(location, soil):  # type: ignore[no-untyped-def]
    """What ``write_soil_profile_edit`` stores for a bed without soil analyses: precondition, hand entries, derive."""
    from datetime import UTC, datetime

    from app.common.exceptions import PlanError
    from app.domain.engines.soil_analysis_engine import derive_profile, hand_values_after_edit, read_instant

    current = location.soil_profile.model_dump(mode="json", exclude_none=True) if location.soil_profile else {}
    if soil.check_last_analysis_at and read_instant(current.get("last_analysis_at")) != read_instant(
        soil.expected_last_analysis_at
    ):
        raise PlanError("soil_profile.stale", "stale", status_code=409, field="soil_profile.last_analysis_at")
    if soil.profile is None:
        return None
    if "hand_values" not in current:
        current = derive_profile(current, [])
    staged = {k: v for k, v in soil.profile.items() if k not in ("last_analysis_at", "hand_values")}
    staged["hand_values"] = hand_values_after_edit(current, soil.profile, datetime.now(UTC))
    return derive_profile(staged, [])
