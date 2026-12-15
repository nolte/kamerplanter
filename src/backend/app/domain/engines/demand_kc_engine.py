"""REQ-037 §2.1/§3.2 (F-36) — the crop coefficient of one planting run's irrigation demand.

:func:`resolve_demand_kc` decides which Kc the demand calculation uses and what the demand record says about
it: the provenance (``kc_source``, one tier of the cascade in
:func:`app.domain.calculators.crop_coefficient.resolve_kc`) and the notes (``kc_notes``).

The plant-type table of the cascade is reached only when all of these hold:

* the species carries a plant type (``Species.kc_plant_type``);
* the run's location is no tent location (:func:`location_scope`);
* the run's phase is no rest phase (core role ``dormancy`` has no season stage).

Otherwise the cascade runs without the table: phase, species, plant category, global default. A phase Kc and a
species Kc keep their precedence over the table in every case.

The tent set and the vessel set are two named sets on purpose: the soil-water balance (F-29) builds its
fallback reason "vessel" from both.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.common.enums import KcPlantType, KcStage, PlantCategory
from app.domain.calculators.crop_coefficient import KC_DEFAULTS, KC_NOTES, KcNote, KcSource, resolve_kc
from app.domain.engines.phase_role_map import kc_stage

#: Location types that are a tent. A location is a tent location when it has one of these types or lies below
#: a location that has (REQ-037 §3.2): the plant-type table does not apply there.
TENT_LOCATION_TYPES: frozenset[str] = frozenset({"tent"})

#: Location types that are a vessel (REQ-037 §3.2): the plant-type table applies with the note ``open_field_kc``.
#: Its own set - ``bed_soil_hazard.CONTAINER_LOCATION_TYPES`` also holds ``tent`` and lacks ``container``.
VESSEL_LOCATION_TYPES: frozenset[str] = frozenset({"planter", "shelf", "container"})


class KcLocationScope(StrEnum):
    """What the run's location means for the plant-type table."""

    #: A tent location: cascade without the plant-type table.
    TENT = "tent"
    #: A vessel outside a tent: plant-type table, note ``open_field_kc``.
    VESSEL = "vessel"
    #: Every other location type, an empty one included: plant-type table, no note.
    OPEN = "open"


class _Located(Protocol):
    @property
    def location_type_key(self) -> str: ...

    @property
    def parent_location_key(self) -> str | None: ...


def location_scope(location: _Located, get_location: Callable[[str], _Located | None]) -> KcLocationScope:
    """The scope of ``location``, walking up ``parent_location_key`` through ``get_location``.

    A tent anywhere above the location makes it a tent location, whatever its own type. A parent key that
    resolves to nothing ends the walk: a dangling parent is no tent. A cycle in the hierarchy ends it too.
    """
    seen: set[str] = set()
    current: _Located | None = location
    while current is not None:
        if current.location_type_key in TENT_LOCATION_TYPES:
            return KcLocationScope.TENT
        parent_key = current.parent_location_key
        if not parent_key or parent_key in seen:
            break
        seen.add(parent_key)
        current = get_location(parent_key)
    if location.location_type_key in VESSEL_LOCATION_TYPES:
        return KcLocationScope.VESSEL
    return KcLocationScope.OPEN


@dataclass(frozen=True, slots=True)
class DemandKc:
    """The Kc of one demand record, where it came from and what is noted about it."""

    kc: float
    source: KcSource
    notes: tuple[KcNote, ...]


def resolve_demand_kc(
    *,
    phase_kc: float | None,
    species_kc: float | None,
    plant_type: KcPlantType | None,
    phase_name: str | None,
    plant_category: PlantCategory | None,
    scope: KcLocationScope,
) -> DemandKc:
    """Resolve the Kc of a run's demand with its provenance and notes.

    ``phase_name`` is the name the run's ``current_phase_key`` resolved to, ``None`` or ``""`` when there is no
    phase or it resolved to nothing. ``scope`` is :func:`location_scope` of the run's one location.
    """
    stage: KcStage | None = None
    stage_assumed = False
    table_type: KcPlantType | None = None
    if plant_type is not None and scope is not KcLocationScope.TENT:
        stage, stage_assumed = kc_stage(phase_name, plant_type)
        if stage is not None:
            table_type = plant_type

    kc, source = resolve_kc(
        phase_kc=phase_kc,
        species_kc=species_kc,
        plant_type=table_type,
        stage=stage or KcStage.MID,
        plant_category=plant_category,
    )

    noted: set[KcNote] = set()
    if source == "plant_type_default" and table_type is not None:
        if stage_assumed:
            noted.add("stage_assumed")
        if KC_DEFAULTS[table_type].fao56_row is None:
            noted.add("unsourced")
        if scope is KcLocationScope.VESSEL:
            noted.add("open_field_kc")
    elif source in ("category_default", "global_default"):
        noted.add("unsourced")
    return DemandKc(kc=kc, source=source, notes=tuple(note for note in KC_NOTES if note in noted))
