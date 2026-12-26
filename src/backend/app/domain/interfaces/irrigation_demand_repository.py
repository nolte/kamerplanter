"""REQ-037 — ``:IrrigationDemand`` repository interface."""

from abc import ABC, abstractmethod
from datetime import date

from app.domain.models.irrigation_demand import IrrigationDemand


class IIrrigationDemandRepository(ABC):
    @abstractmethod
    def upsert(self, demand: IrrigationDemand) -> IrrigationDemand:
        """Idempotently persist one demand on ``(site_key, run_key, demand_date)``
        within a tenant — rewrites the existing record (every field, a ``None`` included) or inserts a new one plus
        its ``has_irrigation_demand`` (and, for a run-bound demand, ``demand_for_run``) edges."""

    @abstractmethod
    def get_latest_for_run(self, run_key: str, tenant_key: str, *, on_or_before: date) -> IrrigationDemand | None:
        """The most recent actual demand of a planting run dated *on_or_before* (UTC today), or ``None``.

        A look-ahead record (REQ-037 §3.3, ``is_lookahead == true``) is never "the latest demand", whatever its date:
        the bound keeps the following days out, the flag keeps out a following day that has become today before the
        day's computation ran (or while a site is skipped). A record written before F-29 has no flag and is read.
        """

    @abstractmethod
    def get_latest_actual_before(
        self, site_key: str, run_key: str, tenant_key: str, *, before: date
    ) -> IrrigationDemand | None:
        """The newest record of the run at the site dated before *before* that is no look-ahead day, or ``None``.

        The soil-water balance starts the current day from it (REQ-037 §3.1 "Kette und Idempotenz", "Lücken").
        """

    @abstractmethod
    def list_for_site_from(self, site_key: str, *, tenant_key: str, from_day: date) -> list[IrrigationDemand]:
        """Every record of the site dated *from_day* or later, look-ahead days included, by run and then by day.

        Bounded by the data model: one record per run and day, and no day beyond the look-ahead horizon.
        """

    @abstractmethod
    def delete_stale_lookahead(
        self, site_key: str, run_key: str, tenant_key: str, *, keep_from: date, keep_to: date
    ) -> int:
        """Remove the run's look-ahead records dated before *keep_from* or after *keep_to*, with their edges.

        Returns how many went. A following day whose date has passed is stale (it was never computed as an actual
        day); a location that leaves the store keeps no following days, and a shorter horizon keeps none beyond it.
        """
