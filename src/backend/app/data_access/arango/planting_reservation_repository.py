"""Reservations of slots by planting runs and the writes around them (REQ-053 WP 3.2, GP-FR-055/064–066).

``run_planned_at`` edges (planting_runs → slots) carry the time window of a reservation. A slot, a location
and an edge carry no ``tenant_key`` (E-01, #2107): every read below filters on the **run's** tenant inside
the statement, and the caller has resolved the bed through ``location_ownership`` before a key arrives.

**One lock per bed.** Every write below first updates the bed's own ``locations`` document. Two writers of
one bed (a layout, a reservation, a clearing, a quick planting, a slot batch) then serialise: the loser fails
with the write-write conflict (409) instead of committing a state the winner's V-06/V-08 check never saw.
The reservation re-check runs *after* the lock, inside the transaction (``verify``), so a reservation placed
between the service's read and this write cannot slip through.

The lock serialises only transactions that are open at once. The layout writes (a run's layout, a mixed culture,
a quick planting) check V-04/V-06 against a read made *before* their transaction, so a writer whose transaction
opens after another one committed would pass the lock unhindered; they also take the bed's slot-rule fence
(``slot_rules_fence.take_slot_rules``, #2773) with the revision read together with that check's slots.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase
from pydantic import BaseModel

from app.common.datetimes import now_utc
from app.common.exceptions import DuplicateError, WriteConflictError
from app.common.source_changes import SourceAction, SourceChange
from app.data_access.arango import collections as col
from app.data_access.arango.care_event_repository import CARE_EVENT_WRITE_COLLECTIONS, write_care_event
from app.data_access.arango.graph_edges import edges_touching, remove_edges
from app.data_access.arango.plant_identity_lifecycle import PROFILE_WRITE, archive_profiles_of
from app.data_access.arango.slot_rules_fence import lock_bed, require_fence
from app.data_access.arango.species_use import holding_species
from app.data_access.arango.tenant_ownership import verify_entities_ownership
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction
from app.domain.engines.slot_reservation_engine import (
    LIVE_RUN_STATUSES,
    STATE_PLANNED,
    ActivePlant,
    Reservation,
    intersects_year,
    plant_state,
)
from app.domain.interfaces.planting_reservation_repository import IPlantingReservationRepository
from app.domain.models.care_event import MAX_PLANTS_PER_EVENT
from app.domain.models.planting_reservation import (
    ClearBedOutcome,
    ClearBedWrite,
    MixedRunsOutcome,
    MixedRunsWrite,
    PlantingRow,
    QuickPlantedPlant,
    QuickPlantOutcome,
    QuickPlantWrite,
    ReservationReads,
    ReservationWrite,
    RunSlotsWrite,
    SlotThinningOutcome,
    SlotThinningWrite,
)

logger = structlog.get_logger()

#: Statuses of a run that has ended; its reservations are gone (GP-FR-066).
_ENDED_STATUSES = ("completed", "cancelled")
_LIVE_STATUSES = sorted(LIVE_RUN_STATUSES)


_SLOT_EDGES = edges_touching(col.SLOTS)

#: Collections the layout / reservation writes touch.
_RESERVATION_WRITE = (col.LOCATIONS, col.SLOTS, col.HAS_SLOT, col.RUN_PLANNED_AT)
#: ``sites`` anchors the zone stands of the V-08 read (``_ACTIVE_PLANTS_IN_SLOTS``) on the tenant.
_RESERVATION_READ = (col.PLANTING_RUNS, col.PLANT_INSTANCES, col.RUN_CONTAINS, col.SITES)
#: A deleted layout slot takes every edge a slot may carry with it.
_DROP_WRITE = tuple(
    dict.fromkeys((col.LOCATIONS, col.SLOTS, col.HAS_SLOT, col.RUN_PLANNED_AT, *(edge for edge, _ in _SLOT_EDGES)))
)
_DROP_READ = tuple(c for c in (col.PLACED_IN, col.PLANT_INSTANCES, col.PLANTING_RUNS) if c not in _DROP_WRITE)
_RELEASE_WRITE = (col.LOCATIONS, col.RUN_PLANNED_AT)
_RELEASE_READ = (col.SLOTS,)
_CLEAR_WRITE = (
    col.LOCATIONS,
    col.SLOTS,
    col.PLANT_INSTANCES,
    col.PLANTING_RUNS,
    col.RUN_PLANNED_AT,
    *CARE_EVENT_WRITE_COLLECTIONS,
    *PROFILE_WRITE,
)
#: ``sites`` anchors the stand slots of the bed on the tenant (a slot carries none, E-01).
_CLEAR_READ = (col.RUN_CONTAINS, col.RUN_AT_LOCATION, col.SITES)
#: ``species`` is only locked: what names one is stored while it is there (``species_use``, #3505).
_MIXED_WRITE = (
    col.SPECIES,
    col.LOCATIONS,
    col.SLOTS,
    col.HAS_SLOT,
    col.PLANTING_RUNS,
    col.PLANTING_RUN_ENTRIES,
    col.RUN_AT_LOCATION,
    col.HAS_ENTRY,
    col.ENTRY_FOR_SPECIES,
    col.RUN_PLANNED_AT,
)
_QUICK_WRITE = (
    col.SPECIES,
    col.LOCATIONS,
    col.SLOTS,
    col.HAS_SLOT,
    col.PLANTING_RUNS,
    col.PLANTING_RUN_ENTRIES,
    col.RUN_AT_LOCATION,
    col.HAS_ENTRY,
    col.ENTRY_FOR_SPECIES,
    col.PLANT_INSTANCES,
    col.PLACED_IN,
    col.RUN_CONTAINS,
    col.PHASE_HISTORIES,
    col.PHASE_HISTORY_EDGE,
)
#: Thinning a sown slot: its plants with their edges and histories, the slot, the run and the ``thinning`` event.
_THIN_WRITE = tuple(
    dict.fromkeys(
        (
            col.LOCATIONS,
            col.SLOTS,
            col.PLANT_INSTANCES,
            col.PLACED_IN,
            col.RUN_CONTAINS,
            col.PHASE_HISTORIES,
            col.PHASE_HISTORY_EDGE,
            col.PLANTING_RUNS,
            col.SPECIES,
            *CARE_EVENT_WRITE_COLLECTIONS,
        )
    )
)
#: Sowing a slot writes the slot's ``sown_at`` under the bed's lock.
_SOW_WRITE = (col.LOCATIONS, col.SLOTS)
#: The slot roles that can be sown (§11.3): a position slot holds one planted plant, never sown seed.
_SOWABLE_ROLES = ("row", "zone")
#: Thinning re-reads the reservation it was decided on.
#: ``sites`` anchors the slot write on the tenant through the slot's bed (a slot carries none, E-01).
_THIN_READ = (col.RUN_PLANNED_AT, col.SITES)
_SOW_READ = (col.PLANT_INSTANCES, col.SITES)

# ── Queries ──────────────────────────────────────────────────────────────────

#: The reservations on some slots, with the status of their run; the tenant is the run's.
_RESERVATIONS_FOR_SLOTS = """
FOR e IN @@edges
    FILTER e._to IN @ids
    LET run = DOCUMENT(e._from)
    FILTER run != null AND run.tenant_key == @tenant_key
    RETURN {
        slot_key: PARSE_IDENTIFIER(e._to).key,
        run_key: run._key,
        run_status: run.status,
        entry_key: e.entry_key,
        planned_species_key: e.planned_species_key,
        sequence: e.sequence,
        planned_from: e.planned_from,
        planned_until: e.planned_until
    }
"""

#: Sets ``sown_at`` on an unarchived row or zone slot of the bed in which none of the tenant's plants stands and no
#: zone stand grows (``thinned_at``, #2862). A plant stands in the slot its own ``slot_key`` names - selected by it,
#: never through ``placed_in``: that edge stays on a slot a plant left, and a plant moved before #2948 has none to its
#: current slot (#2774). A slot carries no tenant (E-01): the write is anchored on the site of the slot's bed, so a
#: foreign tenant's slot is never written even if the service check were bypassed (zero rows -> the caller's 409).
_MARK_SLOT_SOWN = """
FOR s IN @@slots
    FILTER s._key == @key AND s.location_key == @location_key AND s.archived_at == null AND s.slot_role IN @roles
        AND s.thinned_at == null
    LET location = DOCUMENT(@@locations, s.location_key)
    LET site = location == null ? null : DOCUMENT(@@sites, location.site_key)
    FILTER site != null AND site.tenant_key == @tenant_key
    LET standing = (
        FOR plant IN @@plants
            FILTER plant.slot_key == s._key AND plant.tenant_key == @tenant_key AND plant.removed_on == null
            LIMIT 1
            RETURN 1
    )
    FILTER LENGTH(standing) == 0
    UPDATE s WITH {sown_at: @sown_at, updated_at: @now} IN @@slots
    RETURN NEW._key
"""

#: Clears ``sown_at`` and sets the occupancy of the slot thinned — only while it is still sown on the day read, is no
#: zone stand yet (#2862) and none of the tenant's plants stands in it (selected by its own ``slot_key``, not through
#: ``placed_in``, #2774). Anchored on the tenant through the slot's bed and site, as ``_MARK_SLOT_SOWN``.
_CLEAR_SOWN_SLOT = """
FOR s IN @@slots
    FILTER s._key == @key AND s.location_key == @location_key AND s.archived_at == null AND s.sown_at == @sown_at
        AND s.thinned_at == null
    LET location = DOCUMENT(@@locations, s.location_key)
    LET site = location == null ? null : DOCUMENT(@@sites, location.site_key)
    FILTER site != null AND site.tenant_key == @tenant_key
    LET standing = (
        FOR plant IN @@plants
            FILTER plant.slot_key == s._key AND plant.tenant_key == @tenant_key AND plant.removed_on == null
            LIMIT 1
            RETURN 1
    )
    FILTER LENGTH(standing) == 0
    UPDATE s WITH {sown_at: null, currently_occupied: true, updated_at: @now} IN @@slots
    RETURN NEW._key
"""

#: A sown zone above the quota of single plants becomes a zone stand (§11.3 "Zonen-Bestand", #2862): ``sown_at``
#: stays, ``thinned_at`` marks the stand, the slot is occupied — under the same conditions as ``_CLEAR_SOWN_SLOT``.
_MARK_ZONE_STAND = """
FOR s IN @@slots
    FILTER s._key == @key AND s.location_key == @location_key AND s.archived_at == null AND s.sown_at == @sown_at
        AND s.thinned_at == null AND s.slot_role == "zone"
    LET location = DOCUMENT(@@locations, s.location_key)
    LET site = location == null ? null : DOCUMENT(@@sites, location.site_key)
    FILTER site != null AND site.tenant_key == @tenant_key
    LET standing = (
        FOR plant IN @@plants
            FILTER plant.slot_key == s._key AND plant.tenant_key == @tenant_key AND plant.removed_on == null
            LIMIT 1
            RETURN 1
    )
    FILTER LENGTH(standing) == 0
    UPDATE s WITH {thinned_at: @thinned_at, currently_occupied: true, updated_at: @now} IN @@slots
    RETURN NEW._key
"""

#: Adds the thinned plants (or a zone's target stand, #2862) to the run's ``actual_quantity`` and starts the run only
#: if it is still ``planned`` (decided here, on the run as the transaction sees it, not on the service's earlier
#: read); ``started`` reports whether it did.
_COUNT_THINNED_PLANTS = """
FOR r IN @@runs
    FILTER r._key == @key AND r.tenant_key == @tenant_key AND r.status IN @live
    UPDATE r WITH MERGE(
        {actual_quantity: (r.actual_quantity || 0) + @added, updated_at: @now},
        @activate AND r.status == "planned" ? @activation : {}
    ) IN @@runs
    RETURN {key: NEW._key, started: @activate AND OLD.status == "planned"}
"""

#: The reservation the thinning was decided on, re-read after the bed lock: the run is still the tenant's and live,
#: and still reserves the slot for the same entry - checked before the first write of the transaction.
_RESERVATION_STILL_HELD = """
LET run = DOCUMENT(@run_id)
FILTER run != null AND run.tenant_key == @tenant_key AND run.status IN @live
FOR e IN @@edges
    FILTER e._from == @run_id AND e._to == @slot_id AND (e.entry_key == null ? "" : e.entry_key) == @entry_key
    LIMIT 1
    RETURN 1
"""

#: The reservations of one run, in the order ``create-plants`` consumes them.
_RESERVATIONS_OF_RUN = """
LET run = DOCUMENT(CONCAT(@runs, @run_key))
FILTER run != null AND run.tenant_key == @tenant_key
FOR e IN @@edges
    FILTER e._from == run._id
    SORT e.entry_key, e.sequence
    RETURN {
        slot_key: PARSE_IDENTIFIER(e._to).key,
        run_key: run._key,
        run_status: run.status,
        entry_key: e.entry_key,
        planned_species_key: e.planned_species_key,
        sequence: e.sequence,
        planned_from: e.planned_from,
        planned_until: e.planned_until
    }
"""

#: The plants standing in some slots, with the expected end of their run. A plant stands in the slot its own
#: ``slot_key`` names: selected by it, not through ``placed_in`` (the edge of a slot left stays as history, #2774).
#: A zone stand (``thinned_at``, #2862) stands there too, without a plant, a run or an end: it blocks every window
#: until the bed is cleared. A slot carries no tenant (E-01): the stand is anchored on the site of the slot's bed.
_ACTIVE_PLANTS_IN_SLOTS = """
LET plants = (
    FOR plant IN @@plants
        FILTER plant.slot_key IN @slot_keys AND plant.tenant_key == @tenant_key AND plant.removed_on == null
        LET link = FIRST(FOR r IN @@run_contains FILTER r._to == plant._id AND r.detached_at == null RETURN r)
        LET run = link == null ? null : DOCUMENT(link._from)
        RETURN {
            slot_key: plant.slot_key,
            plant_key: plant._key,
            run_key: run == null ? null : run._key,
            expected_end: run == null ? null : run.planned_until,
            stand: false
        }
)
LET stands = (
    FOR s IN @@slots
        FILTER s._key IN @slot_keys AND s.archived_at == null AND s.thinned_at != null
        LET location = DOCUMENT(@@locations, s.location_key)
        LET site = location == null ? null : DOCUMENT(@@sites, location.site_key)
        FILTER site != null AND site.tenant_key == @tenant_key
        RETURN {slot_key: s._key, plant_key: "", run_key: null, expected_end: null, stand: true}
)
FOR row IN APPEND(plants, stands)
    RETURN row
"""


def _date(value: Any) -> date | None:
    """An ISO date (or datetime) string of a stored document as a ``date``; anything else is ``None``."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _dump(model: BaseModel, **options: Any) -> dict[str, Any]:
    """``model_dump`` through a receiver typed as the pydantic base (see the call-graph sweep's blind-spot ceiling)."""
    return model.model_dump(**options)


def _insert_doc(model: BaseModel, now: str) -> dict[str, Any]:
    """A model as the document to insert: serialised by alias, ``_key`` left to the database, timestamps stamped."""
    data = _dump(model, by_alias=True, exclude_none=True, mode="json")
    data.pop("_key", None)
    data["created_at"] = data["updated_at"] = now
    return data


class _Reads:
    """The two V-08 reads, executed by ``aql`` — the database's, or an open transaction's for the re-check."""

    def __init__(self, aql: Any) -> None:
        self._aql = aql

    def reservations_for(self, slot_keys: list[str], *, tenant_key: str) -> list[Reservation]:
        if not tenant_key:
            raise ValueError("reservations_for needs a tenant_key (an empty tenant is no tenant, #2107).")
        if not slot_keys:
            return []
        rows = self._aql.execute(
            _RESERVATIONS_FOR_SLOTS,
            bind_vars={
                "@edges": col.RUN_PLANNED_AT,
                "ids": [f"{col.SLOTS}/{key}" for key in slot_keys],
                "tenant_key": tenant_key,
            },
        )
        return [_reservation(row) for row in rows]

    def active_plants_in(self, slot_keys: list[str], *, tenant_key: str) -> list[ActivePlant]:
        if not tenant_key:
            raise ValueError("active_plants_in needs a tenant_key (an empty tenant is no tenant, #2107).")
        if not slot_keys:
            return []
        rows = self._aql.execute(
            _ACTIVE_PLANTS_IN_SLOTS,
            bind_vars={
                "@plants": col.PLANT_INSTANCES,
                "@run_contains": col.RUN_CONTAINS,
                "@slots": col.SLOTS,
                "@locations": col.LOCATIONS,
                "@sites": col.SITES,
                "slot_keys": slot_keys,
                "tenant_key": tenant_key,
            },
        )
        return [
            ActivePlant(
                slot_key=row["slot_key"],
                plant_key=row["plant_key"],
                run_key=row["run_key"],
                expected_end=_date(row["expected_end"]),
                stand=bool(row["stand"]),
            )
            for row in rows
        ]


def _reservation(row: dict[str, Any]) -> Reservation:
    return Reservation(
        slot_key=row["slot_key"],
        run_key=row["run_key"],
        entry_key=row.get("entry_key") or "",
        planned_species_key=row.get("planned_species_key") or "",
        sequence=int(row.get("sequence") or 0),
        planned_from=_date(row.get("planned_from")),
        planned_until=_date(row.get("planned_until")),
        run_status=row.get("run_status") or "planned",
    )


class ArangoPlantingReservationRepository(IPlantingReservationRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    # ── Reads ─────────────────────────────────────────────────────────

    def reservations_for(self, slot_keys: list[str], *, tenant_key: str) -> list[Reservation]:
        return _Reads(self._db.aql).reservations_for(slot_keys, tenant_key=tenant_key)

    def active_plants_in(self, slot_keys: list[str], *, tenant_key: str) -> list[ActivePlant]:
        return _Reads(self._db.aql).active_plants_in(slot_keys, tenant_key=tenant_key)

    def reservations_of_run(self, run_key: str, *, tenant_key: str) -> list[Reservation]:
        if not tenant_key:
            raise ValueError("reservations_of_run needs a tenant_key (an empty tenant is no tenant, #2107).")
        rows = cast(
            "Cursor",
            self._db.aql.execute(
                _RESERVATIONS_OF_RUN,
                bind_vars={
                    "@edges": col.RUN_PLANNED_AT,
                    "runs": f"{col.PLANTING_RUNS}/",
                    "run_key": run_key,
                    "tenant_key": tenant_key,
                },
            ),
        )
        return [_reservation(row) for row in rows]

    def list_plantings(
        self, location_key: str, *, tenant_key: str, state: str | None, year: int | None
    ) -> list[PlantingRow]:
        if not tenant_key:
            raise ValueError("list_plantings needs a tenant_key (an empty tenant is no tenant, #2107).")
        plants = self._plant_rows(location_key, tenant_key)
        rows: list[PlantingRow] = []
        planted_pairs = {(run_key, row.slot_key) for row, runs in plants if row.slot_key for run_key in runs}
        for row, _ in plants:
            if year is None or intersects_year(row.planted_on, row.removed_on, year):
                rows.append(row)
        for row in self._planned_rows(location_key, tenant_key):
            if (row.run_key, row.slot_key) in planted_pairs:
                continue  # consumed: the run planted this slot, the plant is the row
            if year is None or intersects_year(row.planned_from, row.planned_until, year):
                rows.append(row)
        if state is not None:
            rows = [row for row in rows if row.state == state]
        rows.sort(key=lambda r: (r.slot_id or "", r.sequence or 0, r.instance_id or ""))
        return rows

    def _planned_rows(self, location_key: str, tenant_key: str) -> list[PlantingRow]:
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                """
            FOR s IN @@slots
                FILTER s.location_key == @location_key AND s.archived_at == null
                FOR e IN @@edges
                    FILTER e._to == s._id
                    LET run = DOCUMENT(e._from)
                    FILTER run != null AND run.tenant_key == @tenant_key AND run.status IN @live
                    RETURN {
                        slot_key: s._key,
                        slot_id: s.slot_id,
                        run_key: run._key,
                        entry_key: e.entry_key,
                        species_key: e.planned_species_key,
                        sequence: e.sequence,
                        planned_from: e.planned_from,
                        planned_until: e.planned_until,
                        slot_role: s.slot_role,
                        sown_at: s.sown_at,
                        thinned_at: s.thinned_at
                    }
            """,
                bind_vars={
                    "@slots": col.SLOTS,
                    "@edges": col.RUN_PLANNED_AT,
                    "location_key": location_key,
                    "tenant_key": tenant_key,
                    "live": _LIVE_STATUSES,
                },
            ),
        )
        return [
            PlantingRow(
                state=STATE_PLANNED,
                slot_key=row["slot_key"],
                slot_id=row["slot_id"],
                species_key=row["species_key"] or "",
                run_key=row["run_key"],
                entry_key=row["entry_key"],
                sequence=row["sequence"],
                planned_from=_date(row["planned_from"]),
                planned_until=_date(row["planned_until"]),
                slot_role=row["slot_role"] or "position",
                sown_at=_date(row["sown_at"]),
                thinned_at=_date(row["thinned_at"]),
            )
            for row in cursor
        ]

    def _plant_rows(self, location_key: str, tenant_key: str) -> list[tuple[PlantingRow, list[str]]]:
        """The bed's plants: those placed in its slots, and the unplaced ones that name the bed.

        The row names the run the plant is in now. With it go all its runs, also those it was detached from: the run
        that planted a slot has used its reservation there, whoever has the plant today (#3444).

        A plant is listed on the slot its own ``slot_key`` names, selected by it and not through ``placed_in``: that
        edge stays on a slot a plant left, and a plant moved before #2948 has none to its current slot (#2774).
        """
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                """
            LET placed = (
                FOR s IN @@slots
                    FILTER s.location_key == @location_key
                    FOR plant IN @@plants
                        FILTER plant.slot_key == s._key
                        RETURN {plant: plant, slot_key: s._key, slot_id: s.slot_id}
            )
            LET loose = (
                FOR plant IN @@plants
                    FILTER plant.location_key == @location_key AND plant.slot_key == null
                    RETURN {plant: plant, slot_key: null, slot_id: null}
            )
            FOR item IN APPEND(placed, loose)
                FILTER item.plant != null AND item.plant.tenant_key == @tenant_key
                LET links = (
                    FOR r IN @@run_contains
                        FILTER r._to == item.plant._id
                        RETURN {run_key: PARSE_IDENTIFIER(r._from).key, attached: r.detached_at == null}
                )
                RETURN {
                    slot_key: item.slot_key,
                    slot_id: item.slot_id,
                    plant_key: item.plant._key,
                    instance_id: item.plant.instance_id,
                    species_key: item.plant.species_key,
                    cultivar_key: item.plant.cultivar_key,
                    planted_on: item.plant.planted_on,
                    removed_on: item.plant.removed_on,
                    termination_type: item.plant.termination_type,
                    run_key: FIRST(links[* FILTER CURRENT.attached].run_key),
                    run_keys: links[*].run_key
                }
            """,
                bind_vars={
                    "@slots": col.SLOTS,
                    "@plants": col.PLANT_INSTANCES,
                    "@run_contains": col.RUN_CONTAINS,
                    "location_key": location_key,
                    "tenant_key": tenant_key,
                },
            ),
        )
        rows: list[tuple[PlantingRow, list[str]]] = []
        for row in cursor:
            removed_on = _date(row.get("removed_on"))
            planting = PlantingRow(
                state=plant_state(removed_on, row.get("termination_type")),
                slot_key=row["slot_key"],
                slot_id=row["slot_id"],
                species_key=row["species_key"],
                cultivar_key=row.get("cultivar_key"),
                plant_key=row["plant_key"],
                instance_id=row["instance_id"],
                run_key=row["run_key"],
                planted_on=_date(row.get("planted_on")),
                removed_on=removed_on,
                termination_type=row.get("termination_type"),
            )
            rows.append((planting, row["run_keys"]))
        return rows

    # ── Locking ───────────────────────────────────────────────────────

    @staticmethod
    def _lock_location(txn: StreamTransaction, location_key: str, now: str, *, must_exist: bool = True) -> None:
        """Write the bed's own document first: two writers of one bed cannot both pass (see the module docstring).

        ``must_exist=False`` for the writes that tidy up after a run (release, drop): a bed that is gone has
        nothing left to serialise with, and the tidying must still go through. The writes that carry slots call
        :func:`lock_bed` with their fence instead.
        """
        lock_bed(txn, location_key, now, revision=None, must_exist=must_exist)

    @staticmethod
    def _edge_doc(run_key: str, slot_key: str, now: str, **properties: Any) -> dict[str, Any]:
        return {
            "_from": f"{col.PLANTING_RUNS}/{run_key}",
            "_to": f"{col.SLOTS}/{slot_key}",
            "planned_at": now,
            "created_at": now,
            **properties,
        }

    # ── Writes ────────────────────────────────────────────────────────

    def place_run_layout(self, write: RunSlotsWrite) -> list[str]:
        created: list[str] = []
        with stream_transaction(
            self._db,
            write=_RESERVATION_WRITE,
            entity="planting_run_slots",
            time_budget_seconds=write.time_budget_seconds,
        ) as txn:
            now = _now()
            require_fence(write.slot_rules_revision, write.slots, write="RunSlotsWrite")
            lock_bed(txn, write.location_key, now, revision=write.slot_rules_revision)
            slots = txn.collection(col.SLOTS)
            has_slot = txn.collection(col.HAS_SLOT)
            planned_at = txn.collection(col.RUN_PLANNED_AT)
            for item in write.slots:
                doc = _insert_doc(item.slot, now)
                doc["location_key"] = write.location_key
                stored = slots.insert(doc, return_new=True)["new"]
                created.append(stored["_key"])
                has_slot.insert(
                    {
                        "_from": f"{col.LOCATIONS}/{write.location_key}",
                        "_to": f"{col.SLOTS}/{stored['_key']}",
                        "created_at": now,
                    }
                )
                planned_at.insert(
                    self._edge_doc(
                        write.run_key,
                        stored["_key"],
                        now,
                        entry_key=item.entry_key,
                        planned_species_key=item.planned_species_key,
                        sequence=item.sequence,
                        planned_from=write.planned_from.isoformat(),
                        planned_until=write.planned_until.isoformat() if write.planned_until else None,
                    )
                )
                txn.check_budget()
        return created

    def set_reservation(self, write: ReservationWrite, verify: Callable[[ReservationReads], None]) -> None:
        with stream_transaction(
            self._db,
            write=_RESERVATION_WRITE,
            read=_RESERVATION_READ,
            entity="planting_run_reservation",
            time_budget_seconds=write.time_budget_seconds,
        ) as txn:
            now = _now()
            self._lock_location(txn, write.location_key, now)
            self._require_usable_slots(txn, write.location_key, write.ordered_slot_keys)
            verify(_Reads(txn.aql))
            txn.aql.execute(
                "FOR e IN @@edges FILTER e._from == @run_id AND e.entry_key == @entry_key REMOVE e IN @@edges",
                bind_vars={
                    "@edges": col.RUN_PLANNED_AT,
                    "run_id": f"{col.PLANTING_RUNS}/{write.run_key}",
                    "entry_key": write.entry_key,
                },
            )
            edges = txn.collection(col.RUN_PLANNED_AT)
            for sequence, slot_key in enumerate(write.ordered_slot_keys, start=1):
                edges.insert(
                    self._edge_doc(
                        write.run_key,
                        slot_key,
                        now,
                        entry_key=write.entry_key,
                        planned_species_key=write.planned_species_key,
                        sequence=sequence,
                        planned_from=write.planned_from.isoformat(),
                        planned_until=write.planned_until.isoformat() if write.planned_until else None,
                    )
                )
                txn.check_budget()

    @staticmethod
    def _require_usable_slots(txn: StreamTransaction, location_key: str, slot_keys: list[str]) -> None:
        """Every slot still exists in the bed and is not history: a slot archived or removed after the read is a 409."""
        usable = list(
            txn.aql.execute(
                """
                FOR s IN @@slots
                    FILTER s._key IN @keys AND s.location_key == @location_key AND s.archived_at == null
                    RETURN s._key
                """,
                bind_vars={"@slots": col.SLOTS, "keys": slot_keys, "location_key": location_key},
            )
        )
        if len(set(usable)) != len(set(slot_keys)):
            raise WriteConflictError("slots", "a slot to reserve was removed or archived concurrently")

    def release_reservation(self, run_key: str, slot_key: str) -> bool:
        with stream_transaction(
            self._db, write=_RELEASE_WRITE, read=_RELEASE_READ, entity="planting_run_reservation"
        ) as txn:
            for location_key in txn.aql.execute(
                "RETURN DOCUMENT(CONCAT(@slots, @key)).location_key",
                bind_vars={"slots": f"{col.SLOTS}/", "key": slot_key},
            ):
                if location_key:
                    self._lock_location(txn, location_key, _now(), must_exist=False)
            removed = list(
                txn.aql.execute(
                    """
                    FOR e IN @@edges
                        FILTER e._from == @run_id AND e._to == @slot_id
                        REMOVE e IN @@edges
                        RETURN 1
                    """,
                    bind_vars={
                        "@edges": col.RUN_PLANNED_AT,
                        "run_id": f"{col.PLANTING_RUNS}/{run_key}",
                        "slot_id": f"{col.SLOTS}/{slot_key}",
                    },
                )
            )
        return bool(removed)

    def drop_run_reservations(self, run_key: str, *, remove_layout_slots: bool) -> int:
        run_id = f"{col.PLANTING_RUNS}/{run_key}"
        with stream_transaction(self._db, write=_DROP_WRITE, read=_DROP_READ, entity="planting_run_reservation") as txn:
            for location_key in txn.aql.execute(
                "RETURN DOCUMENT(CONCAT(@runs, @key)).location_key",
                bind_vars={"runs": f"{col.PLANTING_RUNS}/", "key": run_key},
            ):
                if location_key:
                    self._lock_location(txn, location_key, _now(), must_exist=False)
            slot_ids = list(
                txn.aql.execute(
                    "FOR e IN @@edges FILTER e._from == @run_id RETURN e._to",
                    bind_vars={"@edges": col.RUN_PLANNED_AT, "run_id": run_id},
                )
            )
            if not slot_ids:
                return 0
            txn.aql.execute(
                "FOR e IN @@edges FILTER e._from == @run_id REMOVE e IN @@edges",
                bind_vars={"@edges": col.RUN_PLANNED_AT, "run_id": run_id},
            )
            if remove_layout_slots:
                self._remove_orphan_layout_slots(txn, slot_ids)
        logger.info(
            "planting_reservation.run_reservations_dropped",
            run_key=run_key,
            edges=len(slot_ids),
            layout_slots_removed=remove_layout_slots,
        )
        return len(slot_ids)

    @staticmethod
    def _remove_orphan_layout_slots(txn: StreamTransaction, slot_ids: list[str]) -> None:
        """Delete the layout slots that nothing uses any more: unoccupied, unarchived, unreserved, no plant ever.

        "No plant ever" is both: no ``placed_in`` edge (the slot's rotation history) and no plant whose own
        ``slot_key`` names it - a plant moved here before #2948 has no edge to it, and deleting its slot would leave
        it a ``slot_key`` no bed reader finds (#2774).
        """
        free = list(
            txn.aql.execute(
                """
                FOR s IN @@slots
                    FILTER s._id IN @ids AND s.geometry_source == 'layout'
                        AND s.currently_occupied != true AND s.archived_at == null
                    LET reserved = LENGTH(FOR e IN @@planned FILTER e._to == s._id LIMIT 1 RETURN 1)
                    LET planted = LENGTH(FOR p IN @@placed_in FILTER p._to == s._id LIMIT 1 RETURN 1)
                    LET standing = LENGTH(FOR plant IN @@plants FILTER plant.slot_key == s._key LIMIT 1 RETURN 1)
                    FILTER reserved == 0 AND planted == 0 AND standing == 0
                    RETURN s._id
                """,
                bind_vars={
                    "@slots": col.SLOTS,
                    "@planned": col.RUN_PLANNED_AT,
                    "@placed_in": col.PLACED_IN,
                    "@plants": col.PLANT_INSTANCES,
                    "ids": slot_ids,
                },
            )
        )
        if not free:
            return
        for edge, field_name in _SLOT_EDGES:
            remove_edges(txn, edge, field_name, free)
        txn.aql.execute(
            "FOR s IN @@slots FILTER s._id IN @ids REMOVE s IN @@slots",
            bind_vars={"@slots": col.SLOTS, "ids": free},
        )

    def clear_bed(self, write: ClearBedWrite) -> ClearBedOutcome:
        with stream_transaction(
            self._db,
            write=_CLEAR_WRITE,
            read=_CLEAR_READ,
            entity="bed_clearing",
            time_budget_seconds=write.time_budget_seconds,
        ) as txn:
            now = _now()
            self._lock_location(txn, write.location_key, now)
            plants = self._live_plants(txn, write.location_key, write.tenant_key)
            plant_ids = [p["id"] for p in plants]
            runs = self._runs_to_end(txn, write.location_key, write.tenant_key, plant_ids)
            end_status = "cancelled" if write.termination_type == "cancelled" else "completed"
            plant_updates = {"removed_on": write.removed_on.isoformat(), "termination_type": write.termination_type}
            removed = txn.aql.execute(
                "FOR p IN @@plants FILTER p._id IN @ids UPDATE p WITH MERGE(@fields, {updated_at: @now}) IN @@plants "
                "RETURN {old: OLD, new: NEW}",
                bind_vars={"@plants": col.PLANT_INSTANCES, "ids": plant_ids, "fields": plant_updates, "now": now},
            )
            for row in removed:
                plant_key = str(row["new"]["_key"])
                txn.report_change(
                    SourceChange(col.PLANT_INSTANCES, plant_key, SourceAction.EDITED, row["new"], row["old"])
                )
            archive_profiles_of(txn, [p["key"] for p in plants], now=now_utc())
            run_ids = [r["id"] for r in runs]
            txn.aql.execute(
                "FOR r IN @@runs FILTER r._id IN @ids "
                "UPDATE r WITH {status: @status, completed_at: @now, updated_at: @now} IN @@runs",
                bind_vars={"@runs": col.PLANTING_RUNS, "ids": run_ids, "status": end_status, "now": now},
            )
            touched_slots = (
                {p["slot_id"] for p in plants if p["slot_id"]}
                | set(
                    txn.aql.execute(
                        "FOR e IN @@edges FILTER e._from IN @ids RETURN DISTINCT e._to",
                        bind_vars={"@edges": col.RUN_PLANNED_AT, "ids": run_ids},
                    )
                )
                # A zone stand ends with the bed, also one whose run ended before (#2862).
                | set(
                    txn.aql.execute(
                        "FOR s IN @@slots FILTER s.location_key == @location_key AND s.archived_at == null "
                        "AND s.thinned_at != null "
                        "LET location = DOCUMENT(@@locations, s.location_key) "
                        "LET site = location == null ? null : DOCUMENT(@@sites, location.site_key) "
                        "FILTER site != null AND site.tenant_key == @tenant_key RETURN s._id",
                        bind_vars={
                            "@slots": col.SLOTS,
                            "@locations": col.LOCATIONS,
                            "@sites": col.SITES,
                            "location_key": write.location_key,
                            "tenant_key": write.tenant_key,
                        },
                    )
                )
            )
            txn.aql.execute(
                "FOR e IN @@edges FILTER e._from IN @ids REMOVE e IN @@edges",
                bind_vars={"@edges": col.RUN_PLANNED_AT, "ids": run_ids},
            )
            archived, released = self._archive_or_release(txn, sorted(touched_slots), now)
            plant_keys = [p["key"] for p in plants]
            event = write.event.model_copy(update={"plant_keys": plant_keys[:MAX_PLANTS_PER_EVENT]})
            stored = write_care_event(txn, event, now)
        logger.info(
            "bed_clearing.done",
            location_key=write.location_key,
            plants=len(plant_keys),
            runs=len(run_ids),
            archived=archived,
            released=released,
        )
        return ClearBedOutcome(
            plants_removed=len(plant_keys),
            runs_completed=len(run_ids),
            slots_archived=archived,
            slots_released=released,
            care_event_key=stored["_key"],
            removed_plant_keys=plant_keys,
        )

    @staticmethod
    def _live_plants(txn: StreamTransaction, location_key: str, tenant_key: str) -> list[dict[str, Any]]:
        """The tenant's plants standing in the bed: placed in its slots, or naming the bed without a slot.

        A plant stands in the slot its own ``slot_key`` names, selected by it and not through ``placed_in``: a plant
        that moved to another bed must not be removed with this one, and one moved here before #2948 (no edge to its
        current slot) must be (#2774).
        """
        return list(
            txn.aql.execute(
                """
                LET placed = (
                    FOR s IN @@slots
                        FILTER s.location_key == @location_key
                        FOR plant IN @@plants
                            FILTER plant.slot_key == s._key
                            RETURN {plant: plant, slot_id: s._id}
                )
                LET loose = (
                    FOR plant IN @@plants
                        FILTER plant.location_key == @location_key AND plant.slot_key == null
                        RETURN {plant: plant, slot_id: null}
                )
                FOR item IN APPEND(placed, loose)
                    FILTER item.plant != null AND item.plant.tenant_key == @tenant_key
                        AND item.plant.removed_on == null
                    RETURN DISTINCT {id: item.plant._id, key: item.plant._key, slot_id: item.slot_id}
                """,
                bind_vars={
                    "@slots": col.SLOTS,
                    "@plants": col.PLANT_INSTANCES,
                    "location_key": location_key,
                    "tenant_key": tenant_key,
                },
            )
        )

    @staticmethod
    def _runs_to_end(
        txn: StreamTransaction, location_key: str, tenant_key: str, plant_ids: list[str]
    ) -> list[dict[str, Any]]:
        """The tenant's active or harvesting runs of the bed: those that planted it and those placed at it."""
        return list(
            txn.aql.execute(
                """
                LET by_plant = (
                    FOR e IN @@run_contains FILTER e._to IN @plant_ids AND e.detached_at == null
                        RETURN DOCUMENT(e._from)
                )
                LET by_place = (
                    FOR e IN @@at_location FILTER e._to == @location_id RETURN DOCUMENT(e._from)
                )
                FOR run IN APPEND(by_plant, by_place)
                    FILTER run != null AND run.tenant_key == @tenant_key AND run.status IN ['active', 'harvesting']
                    LET standing_elsewhere = LENGTH(
                        FOR e IN @@run_contains
                            FILTER e._from == run._id AND e.detached_at == null AND e._to NOT IN @plant_ids
                            LET other = DOCUMENT(e._to)
                            FILTER other != null AND other.removed_on == null
                            LIMIT 1
                            RETURN 1
                    )
                    FILTER standing_elsewhere == 0
                    RETURN DISTINCT {id: run._id, key: run._key}
                """,
                bind_vars={
                    "@run_contains": col.RUN_CONTAINS,
                    "@at_location": col.RUN_AT_LOCATION,
                    "plant_ids": plant_ids,
                    "location_id": f"{col.LOCATIONS}/{location_key}",
                    "tenant_key": tenant_key,
                },
            )
        )

    @staticmethod
    def _archive_or_release(txn: StreamTransaction, slot_ids: list[str], now: str) -> tuple[int, int]:
        """Slots nothing live reserves any more become history; one a later planned run reserves is only freed.

        A freed slot loses the sowing and the zone stand of the ended run (``sown_at``, ``thinned_at``, #2862): they
        are not the later run's.
        """
        if not slot_ids:
            return 0, 0
        still_reserved = set(
            txn.aql.execute(
                """
                FOR e IN @@edges
                    FILTER e._to IN @ids
                    LET run = DOCUMENT(e._from)
                    FILTER run != null AND run.status IN @live
                    RETURN DISTINCT e._to
                """,
                bind_vars={"@edges": col.RUN_PLANNED_AT, "ids": slot_ids, "live": _LIVE_STATUSES},
            )
        )
        archive = [s for s in slot_ids if s not in still_reserved]
        release = [s for s in slot_ids if s in still_reserved]
        if archive:
            txn.aql.execute(
                "FOR s IN @@slots FILTER s._id IN @ids "
                "UPDATE s WITH {currently_occupied: false, archived_at: @now, updated_at: @now} IN @@slots",
                bind_vars={"@slots": col.SLOTS, "ids": archive, "now": now},
            )
        if release:
            txn.aql.execute(
                "FOR s IN @@slots FILTER s._id IN @ids "
                "UPDATE s WITH {currently_occupied: false, sown_at: null, thinned_at: null, updated_at: @now} "
                "IN @@slots",
                bind_vars={"@slots": col.SLOTS, "ids": release, "now": now},
            )
        return len(archive), len(release)

    def create_mixed_runs(self, write: MixedRunsWrite) -> MixedRunsOutcome:
        run_keys: list[str] = []
        slot_keys: list[str] = []
        with (
            lock_timeout_as_conflict("mixed_culture_runs"),
            stream_transaction(
                self._db,
                write=_MIXED_WRITE,
                entity="mixed_culture_runs",
                time_budget_seconds=write.time_budget_seconds,
            ) as txn,
            holding_species(txn, [item.entry.species_key for item in write.runs]),
        ):
            now = _now()
            require_fence(
                write.slot_rules_revision, [slot for run in write.runs for slot in run.slots], write="MixedRunsWrite"
            )
            lock_bed(txn, write.location_key, now, revision=write.slot_rules_revision)
            location_id = f"{col.LOCATIONS}/{write.location_key}"
            for item in write.runs:
                run_key = txn.collection(col.PLANTING_RUNS).insert(_insert_doc(item.run, now), return_new=True)["new"][
                    "_key"
                ]
                run_keys.append(run_key)
                run_id = f"{col.PLANTING_RUNS}/{run_key}"
                txn.collection(col.RUN_AT_LOCATION).insert({"_from": run_id, "_to": location_id, "created_at": now})
                entry_doc = _insert_doc(item.entry, now)
                entry_doc["run_key"] = run_key
                entry_key = txn.collection(col.PLANTING_RUN_ENTRIES).insert(entry_doc, return_new=True)["new"]["_key"]
                entry_id = f"{col.PLANTING_RUN_ENTRIES}/{entry_key}"
                txn.collection(col.HAS_ENTRY).insert({"_from": run_id, "_to": entry_id, "created_at": now})
                txn.collection(col.ENTRY_FOR_SPECIES).insert(
                    {"_from": entry_id, "_to": f"{col.SPECIES}/{item.entry.species_key}", "created_at": now}
                )
                for reserved in item.slots:
                    doc = _insert_doc(reserved.slot, now)
                    doc["location_key"] = write.location_key
                    stored = txn.collection(col.SLOTS).insert(doc, return_new=True)["new"]
                    slot_keys.append(stored["_key"])
                    txn.collection(col.HAS_SLOT).insert(
                        {"_from": location_id, "_to": f"{col.SLOTS}/{stored['_key']}", "created_at": now}
                    )
                    txn.collection(col.RUN_PLANNED_AT).insert(
                        self._edge_doc(
                            run_key,
                            stored["_key"],
                            now,
                            entry_key=entry_key,
                            planned_species_key=item.entry.species_key,
                            sequence=reserved.sequence,
                            planned_from=item.planned_from.isoformat(),
                            planned_until=item.planned_until.isoformat() if item.planned_until else None,
                        )
                    )
                    txn.check_budget()
                txn.check_budget()
        return MixedRunsOutcome(run_keys=run_keys, created_slot_keys=slot_keys)

    def quick_plant(self, write: QuickPlantWrite) -> QuickPlantOutcome:
        with (
            lock_timeout_as_conflict("quick_planting"),
            stream_transaction(
                self._db,
                write=_QUICK_WRITE,
                entity="quick_planting",
                time_budget_seconds=write.time_budget_seconds,
            ) as txn,
            holding_species(txn, [write.entry.species_key]),
        ):
            now = _now()
            require_fence(write.slot_rules_revision, write.slots, write="QuickPlantWrite")
            lock_bed(txn, write.location_key, now, revision=write.slot_rules_revision)
            location_id = f"{col.LOCATIONS}/{write.location_key}"

            slot_keys: list[str] = []
            slots = txn.collection(col.SLOTS)
            has_slot = txn.collection(col.HAS_SLOT)
            for slot in write.slots:
                doc = _insert_doc(slot, now)
                doc["location_key"] = write.location_key
                stored = slots.insert(doc, return_new=True)["new"]
                slot_keys.append(stored["_key"])
                has_slot.insert({"_from": location_id, "_to": f"{col.SLOTS}/{stored['_key']}", "created_at": now})
                txn.check_budget()

            run_doc = _insert_doc(write.run, now)
            run_key = txn.collection(col.PLANTING_RUNS).insert(run_doc, return_new=True)["new"]["_key"]
            run_id = f"{col.PLANTING_RUNS}/{run_key}"
            txn.collection(col.RUN_AT_LOCATION).insert({"_from": run_id, "_to": location_id, "created_at": now})

            entry_doc = _insert_doc(write.entry, now)
            entry_doc["run_key"] = run_key
            entry_key = txn.collection(col.PLANTING_RUN_ENTRIES).insert(entry_doc, return_new=True)["new"]["_key"]
            entry_id = f"{col.PLANTING_RUN_ENTRIES}/{entry_key}"
            txn.collection(col.HAS_ENTRY).insert({"_from": run_id, "_to": entry_id, "created_at": now})
            txn.collection(col.ENTRY_FOR_SPECIES).insert(
                {"_from": entry_id, "_to": f"{col.SPECIES}/{write.entry.species_key}", "created_at": now}
            )

            plant_keys = self._insert_plants(txn, write.plants, run_id, slot_keys, now)
            if write.run_history is not None:
                self._insert_history(txn, write.run_history, run_key, now)
        return QuickPlantOutcome(
            run_key=run_key,
            entry_key=entry_key,
            created_slot_keys=slot_keys,
            plant_keys=plant_keys,
            created_at=datetime.fromisoformat(now),
        )

    # ── Sowing and thinning a row/zone slot (REQ-053 §11.3 "gesät", W-015) ──

    def mark_slot_sown(self, location_key: str, slot_key: str, *, sown_at: date, tenant_key: str) -> bool:
        if not tenant_key:
            raise ValueError("mark_slot_sown needs a tenant_key (an empty tenant is no tenant, #2107).")
        with stream_transaction(self._db, write=_SOW_WRITE, read=_SOW_READ, entity="slot_sowing") as txn:
            now = _now()
            self._lock_location(txn, location_key, now)
            touched = list(
                txn.aql.execute(
                    _MARK_SLOT_SOWN,
                    bind_vars={
                        "@slots": col.SLOTS,
                        "@plants": col.PLANT_INSTANCES,
                        "key": slot_key,
                        "location_key": location_key,
                        "tenant_key": tenant_key,
                        "sown_at": sown_at.isoformat(),
                        "roles": list(_SOWABLE_ROLES),
                        "@locations": col.LOCATIONS,
                        "@sites": col.SITES,
                        "now": now,
                    },
                )
            )
        return bool(touched)

    def thin_sown_slot(self, write: SlotThinningWrite) -> SlotThinningOutcome:
        if not write.tenant_key:
            raise ValueError("thin_sown_slot needs a tenant_key (an empty tenant is no tenant, #2107).")
        try:
            return self._thin_sown_slot(write)
        except (DuplicateError, WriteConflictError) as exc:
            # An instance id taken since the service read the bed's ids (unique per tenant, #2065) reaches us as 1210
            # or, depending on how far the winner got, as 1200: the request lost a race, it is not a bad request -
            # 409, and the transaction wrote nothing (#1458).
            if isinstance(exc, WriteConflictError):
                raise
            raise WriteConflictError("plant_instances", "an instance id was taken concurrently") from None

    def _thin_sown_slot(self, write: SlotThinningWrite) -> SlotThinningOutcome:
        with (
            lock_timeout_as_conflict("slot_thinning"),
            stream_transaction(
                self._db,
                write=_THIN_WRITE,
                read=_THIN_READ,
                entity="slot_thinning",
                time_budget_seconds=write.time_budget_seconds,
            ) as txn,
        ):
            now = _now()
            self._lock_location(txn, write.location_key, now)
            run_id = f"{col.PLANTING_RUNS}/{write.run_key}"
            held = list(
                txn.aql.execute(
                    _RESERVATION_STILL_HELD,
                    bind_vars={
                        "@edges": col.RUN_PLANNED_AT,
                        "run_id": run_id,
                        "slot_id": f"{col.SLOTS}/{write.slot_key}",
                        "entry_key": write.entry_key,
                        "tenant_key": write.tenant_key,
                        "live": _LIVE_STATUSES,
                    },
                )
            )
            if not held:
                raise WriteConflictError("run_planned_at", "the reservation of the slot was released concurrently")
            # Re-read after the lock: the slot must still be the sown, plantless slot the service read. A zone above
            # the quota keeps ``sown_at`` and becomes a zone stand instead of its plants (#2862).
            stand = write.stand_quantity is not None
            slot_vars: dict[str, Any] = {
                "@slots": col.SLOTS,
                "@plants": col.PLANT_INSTANCES,
                "@locations": col.LOCATIONS,
                "@sites": col.SITES,
                "key": write.slot_key,
                "location_key": write.location_key,
                "tenant_key": write.tenant_key,
                "sown_at": write.sown_at.isoformat(),
                "now": now,
            }
            if stand:
                slot_vars["thinned_at"] = str(write.thinned_on or write.sown_at)
                cleared = list(txn.aql.execute(_MARK_ZONE_STAND, bind_vars=slot_vars))
            else:
                cleared = list(txn.aql.execute(_CLEAR_SOWN_SLOT, bind_vars=slot_vars))
            if not cleared:
                raise WriteConflictError("slots", "the slot was thinned, re-sown or removed concurrently")
            plant_keys = [] if stand else self._insert_plants(txn, write.plants, run_id, [write.slot_key], now)
            added = write.stand_quantity if write.stand_quantity is not None else len(plant_keys)
            activation: dict[str, Any] = {
                "status": "active",
                "started_at": now,
                "current_phase_key": write.run_phase_key,
                "current_phase_started_at": write.phase_started_at.isoformat(),
            }
            runs: list[dict[str, Any]] = list(
                txn.aql.execute(
                    _COUNT_THINNED_PLANTS,
                    bind_vars={
                        "@runs": col.PLANTING_RUNS,
                        "key": write.run_key,
                        "tenant_key": write.tenant_key,
                        "added": added,
                        "live": _LIVE_STATUSES,
                        "activation": activation,
                        "activate": write.activate_run,
                        "now": now,
                    },
                )
            )
            if not runs:
                raise WriteConflictError("planting_runs", "the run of the sown slot ended concurrently")
            started = bool(runs[0]["started"])
            if started and write.run_history is not None:
                self._insert_history(txn, write.run_history, write.run_key, now)
            # A copy, so the caller's write set keeps the event as it was handed in. A zone stand names no plant: the
            # event is the whole bed's (GP-FR-100).
            event = copy.copy(write.event)
            event.plant_keys = plant_keys[:MAX_PLANTS_PER_EVENT]
            stored = write_care_event(txn, event, now)
        logger.info(
            "slot_thinning.done",
            location_key=write.location_key,
            slot_key=write.slot_key,
            plants=len(plant_keys),
            stand=write.stand_quantity,
            run_started=started,
        )
        return SlotThinningOutcome(
            plant_keys=plant_keys,
            instance_ids=[item.plant.instance_id for item in write.plants],
            care_event_key=stored["_key"],
            run_started=started,
            stand_quantity=write.stand_quantity,
        )

    def _insert_plants(
        self,
        txn: StreamTransaction,
        drafts: list[QuickPlantedPlant],
        run_id: str,
        slot_keys: list[str],
        now: str,
    ) -> list[str]:
        """Insert the drafted plants with their slot, run and history edges; return their keys.

        The insert is raw, through the transaction, so ``PlantInstanceRepository``'s owned-reference check never
        runs. It is therefore run here, for every caller (thinning, quick planting): each draft's ``cultivar_key``
        must be its own tenant's or a global cultivar (#948 rule), else :class:`NotFoundError` aborts the whole
        transaction (#3274). The service checks the same before it drafts; this keeps a forgotten check from storing
        a plant that names another tenant's private cultivar.
        """
        for tenant_key, cultivar_keys in _cultivars_by_tenant(drafts).items():
            verify_entities_ownership(self._db, col.CULTIVARS, cultivar_keys, tenant_key, entity_name="Cultivar")
        with holding_species(txn, [item.plant.species_key for item in drafts]):
            pass  # only the check: the transaction holds ``species`` until it commits
        plants = txn.collection(col.PLANT_INSTANCES)
        placed_in = txn.collection(col.PLACED_IN)
        run_contains = txn.collection(col.RUN_CONTAINS)
        keys: list[str] = []
        for item in drafts:
            slot_key = slot_keys[item.slot_index] if item.slot_index is not None else None
            doc = _insert_doc(item.plant, now)
            if slot_key is not None:
                doc["slot_key"] = slot_key
            stored = plants.insert(doc, return_new=True)["new"]
            plant_key = stored["_key"]
            keys.append(plant_key)
            plant_id = f"{col.PLANT_INSTANCES}/{plant_key}"
            if slot_key is not None:
                placed_in.insert({"_from": plant_id, "_to": f"{col.SLOTS}/{slot_key}", "created_at": now})
            run_contains.insert({"_from": run_id, "_to": plant_id, "created_at": now})
            if item.history is not None:
                self._insert_history(txn, item.history, plant_key, now)
            txn.check_budget()
        return keys

    @staticmethod
    def _insert_history(txn: StreamTransaction, history: BaseModel, owner_key: str, now: str) -> None:
        """A phase-history row and its ``phase_history_edge`` from ``plant_instances/<owner_key>``.

        The run-level row hangs off the *run's* key under the plant collection, exactly as
        ``PlantingRunService.create_plants`` writes it — the edge is how both are read back.
        """
        doc = _insert_doc(history, now)
        doc["plant_instance_key"] = owner_key
        stored = txn.collection(col.PHASE_HISTORIES).insert(doc, return_new=True)["new"]
        txn.collection(col.PHASE_HISTORY_EDGE).insert(
            {
                "_from": f"{col.PLANT_INSTANCES}/{owner_key}",
                "_to": f"{col.PHASE_HISTORIES}/{stored['_key']}",
                "created_at": now,
            }
        )


def _cultivars_by_tenant(drafts: list[QuickPlantedPlant]) -> dict[str, list[str]]:
    """The distinct non-empty ``cultivar_key`` of the drafts, grouped by each plant's own ``tenant_key``.

    A plant's tenant is the one its references are checked against - the rule of
    ``BaseArangoRepository._verify_owned_references``. A plant with a cultivar and no tenant is not skipped: the
    ownership check refuses an empty tenant (``ValueError``), so such a draft fails closed instead of being stored.
    """
    grouped: dict[str, list[str]] = {}
    for item in drafts:
        cultivar_key = item.plant.cultivar_key
        if not cultivar_key:
            continue
        keys = grouped.setdefault(item.plant.tenant_key, [])
        if cultivar_key not in keys:
            keys.append(cultivar_key)
    return grouped
