"""The JSON backup of a garden plan, ``schema_version: "1"`` (REQ-053 GP-FR-140/147, GP-API-004, GP-NFR-051).

What a backup holds is what the **structure** is: the site's plan settings, the locations with their geometry
and soil profile, the garden objects and the slots (in the bed frame, as stored). What it must never hold is
named by the *absence* of a field: there is no plant, task, care event, photo or attachment field, and no
``*_by`` / ``*_user_key`` field and no ``tenant_key`` on any model below, so a new column on ``Location`` or
``GardenObject`` cannot leak into the file by being added to the model — it has to be added here on purpose
(``tests/unit/domain/models/test_garden_plan_export.py`` pins the exclusion).

``key`` values are the stored keys. They are **references inside the file** (a slot names its bed, an object its
parent area), not an identity: the import (GP-FR-141, GP-NFR-051) assigns new keys to everything and rewrites
the references through a key map built from them, so a backup restored into another site or tenant never
collides with, or claims, an existing document.

The site's ``gps_coordinates``, ``name`` of a member, assignments and notes of other documents are not part of
the plan (SR-024); the site contributes only its name and type.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.common.enums import (
    BedStatus,
    GardenObjectType,
    GeometrySource,
    IrrigationZoneType,
    SiteType,
    SlotRole,
    SunExposure,
)
from app.domain.models.bed_soil_hazard import MAX_BED_SOIL_HAZARDS, BedSoilHazard
from app.domain.models.garden_object import GardenObjectProps
from app.domain.models.garden_plan import MAX_PLAN_OBJECTS_PER_SITE, MAX_PLAN_ZONES, MAX_SLOTS_PER_SITE
from app.domain.models.geometry import BedFrameGeometry, Geometry
from app.domain.models.irrigation_zone import COLOR_PATTERN, DEFAULT_ZONE_COLOR
from app.domain.models.parcel_label import ParcelLabel
from app.domain.models.site import LocationLighting, SiteConditions, SoilProfile

SCHEMA_VERSION = "1"

#: What ``GET /plan/export`` writes (GP-FR-172): the whole site, exactly the named beds and objects, or the named
#: beds with everything below them. A partial file is the same ``schema_version "1"`` document - it simply holds less.
type ExportScope = Literal["site", "selection", "subtree"]
EXPORT_SCOPES: tuple[str, ...] = ("site", "selection", "subtree")
#: How many keys one partial export may name (a site holds at most 500 locations and objects, GP-NFR-017).
MAX_EXPORT_KEYS = 100
#: A garden object is addressed in ``keys`` with this prefix, because a location and an object may share a key string.
OBJECT_KEY_PREFIX = "object:"


class _ExportModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")


class ExportSite(_ExportModel):
    name: str
    type: SiteType


class ExportPlanSettings(_ExportModel):
    boundary: Geometry | None = None
    north_angle_deg: float = 0.0
    default_grid_m: float
    adjacency_factor: float
    plan_revision: int = Field(ge=0, description="Informational: the import starts a new revision history.")


class ExportLocation(_ExportModel):
    key: str
    parent_location_key: str | None = None
    name: str
    location_type_key: str
    description: str | None = None
    #: The stable parcel identifier (GP-FR-176, #2759), additive inside ``schema_version "1"``: a file written before
    #: it lacks the key, and the restored bed has none. Read with the location's own rule (one line, ≤ 40 chars).
    parcel_label: ParcelLabel = None
    notes: str | None = None
    geometry: Geometry | None = None
    area_m2: float = 0.0
    height_m: float | None = None
    bed_status: BedStatus = BedStatus.ACTIVE
    sun_exposure: SunExposure = SunExposure.UNKNOWN
    soil_profile: SoilProfile | None = None
    site_conditions: SiteConditions | None = None
    #: The legacy frost override the winter readers still read (WP 3.9), additive inside ``schema_version "1"``
    #: (#2512): ``site_conditions.microclimate.frost_risk`` cannot carry it, because ``normal`` stands for both a
    #: forced ``False`` and "inherit". A file written before #2512 lacks the key; the import then derives it from
    #: the risk. An explicit ``null`` means "inherit from the site type".
    frost_exposed: bool | None = None
    #: The rain exposure override of the soil-water balance (REQ-037 v1.6 §3.1, F-29), additive inside
    #: ``schema_version "1"``: ``null`` = the default of the site type. A file written before lacks the key, and the
    #: restored bed follows its site type. Only a lead imports (SR-010), and the override is the lead's setting.
    rain_exposed: StrictBool | None = None
    irrigation_zone_key: str | None = None
    #: Provenance (WP 7.9): the bed template this bed was placed from. Additive inside ``schema_version "1"``.
    #: The import resolves it against the system templates and the target tenant's own, else drops it and reports
    #: it in ``dropped_references[]``; the template itself is not part of the file.
    template_key: str | None = Field(default=None, min_length=1, max_length=200)
    locked: bool = False
    z_order: int = 0
    pitch_m: float | None = None
    #: The crop-rotation flags of the bed (GP-FR-137, #2544), additive inside ``schema_version "1"``. A file written
    #: before #2544 lacks both keys; the restored bed then is not exempt and follows its type (``null``). Strict,
    #: unlike the older flags: no file ever carried them as ``"yes"`` / ``1``, so a JSON boolean is all that is read.
    #: Both ``true`` is refused by the import (``import.rotation_exempt_and_enabled``), as the PATCH refuses it.
    rotation_exempt: StrictBool = False
    rotation_enabled: StrictBool | None = None
    #: The tent rules of the location (W-016, WP 10.11), additive inside ``schema_version "1"``: its own
    #: neighbourhood factor and its lighting. A file written before lacks both keys; the restored location then
    #: follows the site's factor and has no lighting (``null``), the stored default.
    adjacency_factor: float | None = None
    lighting: LocationLighting | None = None
    #: The bed's confirmed soil hazards (REQ-054 §5.2, R19, #2888 F-20), additive inside ``schema_version "1"``: a file
    #: written before lacks the key, and the restored bed has none. Only the hazard key, the date and the source
    #: category travel - no person, and no host list (it resolves from the knowledge table of the importing
    #: installation). A hazard key outside ``SoilHazard`` refuses the file. The import keeps what the target type takes
    #: (REQ-053 v1.61 §11.3a Nr. 5): every hazard at a bed, ``juglone`` at a location that is no bed; it drops the rest
    #: and reports each (``dropped_references[]``, field ``soil_hazards.<hazard>``, reason ``container`` or
    #: ``not_a_bed``).
    soil_hazards: list[BedSoilHazard] = Field(default_factory=list, max_length=MAX_BED_SOIL_HAZARDS)


class ExportSlot(_ExportModel):
    key: str
    slot_id: str
    location_key: str
    slot_role: SlotRole = SlotRole.POSITION
    capacity_plants: int = 1
    #: Expressed in the bed frame of ``location_key`` (§9.2), exactly as stored.
    geometry: BedFrameGeometry | None = None
    row_index: int | None = None
    sequence: int | None = None
    geometry_source: GeometrySource | None = None
    container_volume_l: float | None = None
    planned_spacing_cm: float | None = None


class ExportGardenObject(_ExportModel):
    key: str
    parent_location_key: str | None = None
    object_type: GardenObjectType
    label: str = ""
    geometry: Geometry
    props: GardenObjectProps
    off_site: bool = False
    locked: bool = False
    z_order: int = 0
    notes: str | None = None


class ExportZone(_ExportModel):
    """An irrigation zone (GP-FR-140, §20.11).

    Which beds a zone covers is carried by ``ExportLocation.irrigation_zone_key`` (a reference to ``key`` here),
    not repeated on the zone. ``water_source_key`` names a ``water_source`` garden object *of the file*.

    Never in the file, by absence: ``actuator_key``, ``flow_rate_ha_entity_id`` and ``flow_rate_source`` - the
    technical coupling is re-made by a person with the ``technical`` scope after a restore (GP-FR-141, SR-014).
    """

    key: str
    name: str = Field(min_length=1, max_length=200)
    irrigation_type: IrrigationZoneType = IrrigationZoneType.MANUAL
    water_source_key: str | None = None
    application_efficiency: float | None = Field(default=None, gt=0, le=1)
    flow_rate_l_per_min: float | None = Field(default=None, gt=0)
    color: str = Field(default=DEFAULT_ZONE_COLOR, pattern=COLOR_PATTERN)
    schedule_hint: str | None = Field(default=None, max_length=500)


class GardenPlanExport(BaseModel):
    """``GET /sites/{key}/plan/export`` — the whole structure of one site's plan."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "schema_version": "1",
                    "exported_at": "2026-10-18T09:30:00Z",
                    "site": {"name": "Garten", "type": "outdoor"},
                    "plan": {
                        "boundary": {"kind": "rect", "origin": [0, 0], "width_m": 10, "length_m": 6, "rotation_deg": 0},
                        "north_angle_deg": 0,
                        "default_grid_m": 0.5,
                        "adjacency_factor": 1.0,
                        "plan_revision": 12,
                    },
                    "locations": [],
                    "slots": [],
                    "garden_objects": [],
                    "zones": [],
                }
            ]
        }
    )

    schema_version: Literal["1"] = SCHEMA_VERSION  # type: ignore[assignment]
    exported_at: datetime
    site: ExportSite
    plan: ExportPlanSettings | None = None
    locations: list[ExportLocation] = Field(default_factory=list)
    slots: list[ExportSlot] = Field(default_factory=list)
    garden_objects: list[ExportGardenObject] = Field(default_factory=list)
    #: Additive inside ``schema_version "1"``: a file written before WP 7.2 has no ``zones`` and reads as ``[]``.
    zones: list[ExportZone] = Field(default_factory=list, max_length=MAX_PLAN_ZONES)


class GardenPlanImportDocument(GardenPlanExport):
    """A backup **as the import reads it** (#2542 W-1): the lists of an untrusted file are capped before any lookup.

    A file may not hold more locations, garden objects or slots than one site may (GP-NFR-017); without the caps
    an oversized file was read whole and every one of its beds resolved its zone and substrate before
    ``_check_quotas`` refused it. The caps sit here and not on :class:`GardenPlanExport`, because that model is
    also what the export *writes*: the location quota is enforced by the plan batch and the import, but a location
    created through the site API is not counted against it, so a site above the quota must still be exportable.
    """

    locations: list[ExportLocation] = Field(default_factory=list, max_length=MAX_PLAN_OBJECTS_PER_SITE)
    slots: list[ExportSlot] = Field(default_factory=list, max_length=MAX_SLOTS_PER_SITE)
    garden_objects: list[ExportGardenObject] = Field(default_factory=list, max_length=MAX_PLAN_OBJECTS_PER_SITE)
