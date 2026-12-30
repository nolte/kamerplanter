"""ArangoDB reads behind the aggregated calendar (REQ-015, #1638).

Moved verbatim out of
:class:`~app.domain.engines.calendar_aggregation_engine.CalendarAggregationEngine`,
which ran these queries against a ``StandardDatabase`` it held — an engine
with a persistence handle, one layer below where a handle may live (NFR-001).

**Phase source** (#3433). The two plant queries join the species' phases in the
same statement, one round trip whatever the number of plants: the entries of its
phase sequence with the species' own durations (#3402), or its growth phases when
it has no sequence. See :mod:`app.data_access.arango.species_phases`.

**Window bounds compare instants** (#1784): ``DATE_TIMESTAMP`` on both sides,
see :mod:`app.data_access.arango.query_builder`. Compared as text, an entry half
a second inside a bound spelled ``…:00.5Z`` fell outside a bound spelled
``…:00+00:00``.
"""

from typing import cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.fertilizer_repository import visible_fertilizer_labels
from app.data_access.arango.nutrient_plan_repository import readable_plan_or_null
from app.data_access.arango.species_phases import (
    SPECIES_PHASES,
    SPECIES_PHASES_PROJECTION,
    phase_name_of,
    with_effective_phases,
)
from app.data_access.arango.tenant_scope import readable_or_null
from app.domain.interfaces.calendar_source_repository import ICalendarSourceRepository

#: The stored cultivar a plant names, when its tenant may read it (own, global or granted), else ``null``. The plant
#: is the tenant's, the key on it is not proof of read access: a row written before the reference was verified (#948)
#: may name another tenant's private cultivar, whose watering overrides must not shape this tenant's forecast (#3254).
_READABLE_STORED_CULTIVAR = readable_or_null(doc_var="stored_cultivar")

#: The stored species a plant names, when its tenant may read it (own, global or granted), else ``null``. Same reason
#: as the cultivar: a legacy row may name another tenant's private species, whose lifecycle would otherwise put its
#: phase names into this tenant's calendar titles and its phase durations into this tenant's forecast (#3274). The
#: ``has_phase_sequence`` and ``has_lifecycle`` walks start from this document's ``_id``, never from the stored key.
_READABLE_STORED_SPECIES = readable_or_null(doc_var="stored_species")

#: The nutrient plan behind a plant's ``follows_plan`` edge, when its tenant may read it (own or global, the rule of
#: ``get_readable_or_raise``), else ``null`` (#3274). An edge written before #950 may point at another tenant's plan,
#: whose name and dosages would otherwise reach this tenant's event metadata.
_READABLE_STORED_PLAN = readable_plan_or_null(doc_var="stored_plan")


class ArangoCalendarSourceRepository(ICalendarSourceRepository):
    """Read-only, multi-collection: not a ``BaseArangoRepository`` of any one collection."""

    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def list_tasks_due(self, start: str, end: str, *, tenant_key: str) -> list[dict]:
        aql = f"""
        FOR t IN {col.TASKS}
          FILTER DATE_TIMESTAMP(t.due_date) != null
          FILTER DATE_TIMESTAMP(t.due_date) >= DATE_TIMESTAMP(@start)
            AND DATE_TIMESTAMP(t.due_date) <= DATE_TIMESTAMP(@end)
          FILTER t.tenant_key == @tenant_key
          RETURN t
        """
        bind = {"start": start, "end": end, "tenant_key": tenant_key}
        return list(self._db.aql.execute(aql, bind_vars=bind))

    def list_phase_timeline_rows(self, *, tenant_key: str) -> list[dict]:
        aql = f"""
        FOR pi IN {col.PLANT_INSTANCES}
          FILTER pi.removed_on == null
          FILTER pi.tenant_key == @tenant_key
          LET run_edge = FIRST(
            FOR e IN {col.RUN_CONTAINS}
              FILTER e._to == pi._id AND e.detached_at == null
              RETURN e
          )
          LET run = run_edge != null ? DOCUMENT(run_edge._from) : null
          FILTER run == null OR run.status IN ["active", "harvesting"]
          LET stored_species = pi.species_key != null
            ? DOCUMENT(CONCAT("{col.SPECIES}/", pi.species_key)) : null
          LET species = {_READABLE_STORED_SPECIES}{SPECIES_PHASES}
          FILTER LENGTH(gps) > 0 OR LENGTH(sequence_phases) > 0
          LET histories = (
            FOR ph IN {col.PHASE_HISTORIES}
              FILTER ph.plant_instance_key == pi._key
              FILTER ph.undone_at == null
              RETURN ph
          )
          RETURN {{
            plant_key: pi._key,
            instance_id: pi.instance_id,
            plant_name: pi.plant_name,
            species_key: pi.species_key,
            current_phase: {phase_name_of("pi")},
            current_phase_key: pi.current_phase_key,
            run_key: run._key,
            run_name: run.name,
            {SPECIES_PHASES_PROJECTION},
            phase_histories: histories
          }}
        """
        rows = cast(Cursor, self._db.aql.execute(aql, bind_vars={"tenant_key": tenant_key}))
        return [with_effective_phases(row) for row in rows]

    def list_maintenance_logs(self, start: str, end: str, *, tenant_key: str) -> list[dict]:
        # A maintenance log carries no tenant of its own (``MaintenanceLog`` has
        # no ``tenant_key``); it belongs to the tenant of its tank, which the
        # tank router stamps from the request context on create (#1704).
        aql = f"""
        FOR m IN {col.MAINTENANCE_LOGS}
          FILTER DATE_TIMESTAMP(m.performed_at) != null
          FILTER DATE_TIMESTAMP(m.performed_at) >= DATE_TIMESTAMP(@start)
            AND DATE_TIMESTAMP(m.performed_at) <= DATE_TIMESTAMP(@end)
          LET tank = DOCUMENT(CONCAT("{col.TANKS}/", m.tank_key))
          FILTER tank != null AND tank.tenant_key == @tenant_key
          RETURN m
        """
        bind = {"start": start, "end": end, "tenant_key": tenant_key}
        return list(self._db.aql.execute(aql, bind_vars=bind))

    def list_watering_logs(self, start: str, end: str, *, tenant_key: str) -> list[dict]:
        # Every creator stamps ``tenant_key`` on the log (router, watering
        # service, care-reminder confirmation). The resolved plant names are
        # held to the same tenant so a stray foreign key cannot surface a
        # foreign plant's name either (#1704).
        aql = f"""
        FOR w IN {col.WATERING_LOGS}
          FILTER DATE_TIMESTAMP(w.logged_at) != null
          FILTER DATE_TIMESTAMP(w.logged_at) >= DATE_TIMESTAMP(@start)
            AND DATE_TIMESTAMP(w.logged_at) <= DATE_TIMESTAMP(@end)
          FILTER w.tenant_key == @tenant_key
          LET plant_names = (
            FOR pk IN (w.plant_keys || [])
              LET pi = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", pk))
              FILTER pi != null AND pi.tenant_key == @tenant_key
              RETURN pi.plant_name || pi.instance_id || pk
          )
          RETURN MERGE(w, {{ resolved_plant_names: plant_names }})
        """
        bind = {"start": start, "end": end, "tenant_key": tenant_key}
        return list(self._db.aql.execute(aql, bind_vars=bind))

    def list_watering_forecast_rows(self, *, tenant_key: str) -> list[dict]:
        aql = f"""
        FOR pi IN {col.PLANT_INSTANCES}
          FILTER pi.removed_on == null
          FILTER pi.tenant_key == @tenant_key
          LET cp = FIRST(
            FOR c IN {col.CARE_PROFILES}
              FILTER c.plant_key == pi._key
              RETURN c
          )
          FILTER cp != null
          LET last_confirm = FIRST(
            FOR cc IN {col.CARE_CONFIRMATIONS}
              FILTER cc.plant_key == pi._key
              FILTER cc.reminder_type == "watering"
              FILTER cc.action == "confirmed"
              SORT DATE_TIMESTAMP(cc.confirmed_at) DESC
              LIMIT 1
              RETURN cc
          )
          LET stored_species = pi.species_key != null
            ? DOCUMENT(CONCAT("{col.SPECIES}/", pi.species_key)) : null
          LET species = {_READABLE_STORED_SPECIES}{SPECIES_PHASES}
          LET histories = (
            FOR ph IN {col.PHASE_HISTORIES}
              FILTER ph.plant_instance_key == pi._key
              FILTER ph.undone_at == null
              RETURN ph
          )
          LET stored_cultivar = pi.cultivar_key != null
            ? DOCUMENT(CONCAT("{col.CULTIVARS}/", pi.cultivar_key)) : null
          LET cultivar = {_READABLE_STORED_CULTIVAR}
          LET plan_edge = FIRST(
            FOR e IN {col.FOLLOWS_PLAN}
              FILTER e._from == pi._id
              RETURN e
          )
          LET stored_plan = plan_edge != null ? DOCUMENT(plan_edge._to) : null
          LET plan = {_READABLE_STORED_PLAN}
          LET plan_entries = plan != null ? (
            FOR pe IN {col.NUTRIENT_PLAN_PHASE_ENTRIES}
              FILTER pe.plan_key == plan._key
              SORT pe.sequence_order ASC
              RETURN pe
          ) : []
          RETURN {{
            plant_key: pi._key,
            plant_name: pi.plant_name,
            instance_id: pi.instance_id,
            species_key: pi.species_key,
            site_key: pi.site_key,
            location_key: pi.location_key,
            slot_key: pi.slot_key,
            current_phase: {phase_name_of("pi")},
            current_phase_key: pi.current_phase_key,
            current_phase_started_at: pi.current_phase_started_at,
            planted_on: pi.planted_on,
            container_volume_liters: pi.container_volume_liters,
            substrate_type_override: pi.substrate_type_override,
            care_profile: cp,
            last_watering: last_confirm.confirmed_at,
            {SPECIES_PHASES_PROJECTION},
            phase_histories: histories,
            cultivar_phase_overrides: cultivar.phase_watering_overrides,
            watering_guide_days: (cultivar.watering_guide_override || species.watering_guide).interval_days,
            plan_name: plan.name,
            plan_cycle_restart: plan.cycle_restart_from_sequence,
            plan_entries: plan_entries
          }}
        """
        bind = {"tenant_key": tenant_key}
        rows = cast(Cursor, self._db.aql.execute(aql, bind_vars=bind))
        return [with_effective_phases(row) for row in rows]

    def get_fertilizer_product_names(self, keys: list[str], *, tenant_key: str) -> dict[str, str]:
        """Product names of the fertilizers ``tenant_key`` may see (#1708).

        The keys come out of the tenant's own nutrient plans, but a plan entry
        names its fertilizer by key, and a bare ``get_many`` resolved a foreign
        tenant's private product as readily as a global one. The lookup is the
        shared :func:`~app.data_access.arango.fertilizer_repository.visible_fertilizer_labels`;
        a key it rejects is omitted and the calendar shows the key instead.
        """
        labels = visible_fertilizer_labels(self._db, keys, tenant_key=tenant_key)
        return {key: name or key for key, (name, _brand) in labels.items()}
