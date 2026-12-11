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
        """The most recent demand of a planting run dated *on_or_before* (UTC today), or ``None``.

        The bound keeps a following day of the look-ahead (REQ-037 §3.3) out: it is stored under a later date.
        """

    @abstractmethod
    def get_latest_actual_before(
        self, site_key: str, run_key: str, tenant_key: str, *, before: date
    ) -> IrrigationDemand | None:
        """The newest record of the run at the site dated before *before* that is no look-ahead day, or ``None``.

        The soil-water balance starts the current day from it (REQ-037 §3.1 "Kette und Idempotenz", "Lücken").
        """

    @abstractmethod
    def delete_lookahead_after(self, site_key: str, run_key: str, tenant_key: str, *, after: date) -> int:
        """Remove the run's look-ahead records dated after *after*, with their edges; returns how many went.

        A location that leaves the store keeps no following days, and a shorter horizon keeps none beyond it.
        """
