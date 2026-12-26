"""In-memory doubles for the F-29 soil-water balance task tests (REQ-037 v1.6).

``InMemoryIrrigationDemandRepo`` behaves like ``ArangoIrrigationDemandRepository``: one record per
``(tenant, site, run, demand_date)``, an upsert **replaces the whole record** (the repository is full replace, so a
``None`` clears a stored value), ``get_latest_for_run`` and ``get_latest_actual_before`` skip look-ahead records, and
``delete_stale_lookahead`` removes look-ahead records outside the kept window only. The AQL of each of those reads is
pinned against the real class in ``tests/unit/data_access/arango/test_irrigation_demand_repository.py`` and run on
ArangoDB in ``tests/integration/test_irrigation_demand_lookahead_reads.py``.

``InMemoryCareEvents`` answers ``list_events`` with the filter semantics of the care-event repository: location,
category, the ``performed_at`` window (both ends inclusive), voided events left out on ``exclude_voided``,
superseded events left out unless ``include_superseded``.
"""

from __future__ import annotations

from datetime import date

from app.domain.interfaces.care_event_repository import CareEventFilter, CareEventRow
from app.domain.interfaces.irrigation_demand_repository import IIrrigationDemandRepository
from app.domain.models.care_event import CareEvent
from app.domain.models.irrigation_demand import IrrigationDemand

DemandKey = tuple[str, str, str | None, date]


class InMemoryIrrigationDemandRepo(IIrrigationDemandRepository):
    def __init__(self, records: list[IrrigationDemand] | None = None) -> None:
        self.rows: dict[DemandKey, IrrigationDemand] = {}
        self.upserts: list[IrrigationDemand] = []
        self.deleted: list[DemandKey] = []
        for record in records or []:
            self.rows[self._key(record)] = record

    @staticmethod
    def _key(demand: IrrigationDemand) -> DemandKey:
        return (demand.tenant_key, demand.site_key, demand.run_key, demand.demand_date)

    def upsert(self, demand: IrrigationDemand) -> IrrigationDemand:
        self.upserts.append(demand)
        self.rows[self._key(demand)] = demand
        return demand

    def get_latest_for_run(self, run_key: str, tenant_key: str, *, on_or_before: date) -> IrrigationDemand | None:
        found = [
            d
            for d in self.rows.values()
            if d.run_key == run_key
            and d.tenant_key == tenant_key
            and d.demand_date <= on_or_before
            and not d.is_lookahead
        ]
        return max(found, key=lambda d: d.demand_date, default=None)

    def get_latest_actual_before(
        self, site_key: str, run_key: str, tenant_key: str, *, before: date
    ) -> IrrigationDemand | None:
        found = [
            d
            for d in self.rows.values()
            if (d.tenant_key, d.site_key, d.run_key) == (tenant_key, site_key, run_key)
            and d.demand_date < before
            and not d.is_lookahead
        ]
        return max(found, key=lambda d: d.demand_date, default=None)

    def list_for_site_from(self, site_key: str, *, tenant_key: str, from_day: date) -> list[IrrigationDemand]:
        found = [
            d
            for d in self.rows.values()
            if (d.tenant_key, d.site_key) == (tenant_key, site_key) and d.demand_date >= from_day
        ]
        return sorted(found, key=lambda d: (d.run_key or "", d.demand_date))

    def delete_stale_lookahead(
        self, site_key: str, run_key: str, tenant_key: str, *, keep_from: date, keep_to: date
    ) -> int:
        gone = [
            key
            for key, d in self.rows.items()
            if (d.tenant_key, d.site_key, d.run_key) == (tenant_key, site_key, run_key)
            and not keep_from <= d.demand_date <= keep_to
            and d.is_lookahead
        ]
        for key in gone:
            del self.rows[key]
        self.deleted.extend(gone)
        return len(gone)

    def on(self, day: date, run_key: str = "run1") -> IrrigationDemand:
        """The stored record of *day* (a test helper)."""
        (record,) = [d for d in self.rows.values() if d.demand_date == day and d.run_key == run_key]
        return record

    def days(self, run_key: str = "run1") -> list[date]:
        return sorted(d.demand_date for d in self.rows.values() if d.run_key == run_key)


class InMemoryCareEvents:
    def __init__(self, events: list[CareEvent] | None = None) -> None:
        self.events: list[CareEvent] = list(events or [])
        self.asked: list[tuple[CareEventFilter, str]] = []

    def list_events(self, criteria: CareEventFilter, *, tenant_key: str, offset: int, limit: int) -> list[CareEventRow]:
        self.asked.append((criteria, tenant_key))
        found = [
            e
            for e in self.events
            if e.tenant_key == tenant_key
            and (criteria.location_key is None or e.location_key == criteria.location_key)
            and (criteria.category is None or e.category == criteria.category)
            and (criteria.performed_from is None or e.performed_at >= criteria.performed_from)
            and (criteria.performed_to is None or e.performed_at <= criteria.performed_to)
            and not (criteria.exclude_voided and e.voided_at is not None)
            and (criteria.include_superseded or e.superseded_by_key is None)
        ]
        found.sort(key=lambda e: e.performed_at, reverse=True)
        return [CareEventRow(event=e) for e in found[offset : offset + limit]]
