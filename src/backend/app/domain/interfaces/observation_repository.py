from abc import ABC, abstractmethod
from collections.abc import Generator
from datetime import datetime
from typing import Literal

from app.domain.models.observation import AggregatedReading, ArchivedReading, ReadingRetentions, SensorReading


class IObservationRepository(ABC):
    @abstractmethod
    def insert(self, reading: SensorReading) -> None: ...

    @abstractmethod
    def insert_batch(self, readings: list[SensorReading]) -> int: ...

    @abstractmethod
    def query_raw(
        self,
        sensor_key: str,
        start: datetime,
        end: datetime,
        tenant_key: str,
        limit: int = 1000,
    ) -> list[SensorReading]: ...

    @abstractmethod
    def query_hourly(
        self,
        sensor_key: str,
        start: datetime,
        end: datetime,
        tenant_key: str,
    ) -> list[AggregatedReading]: ...

    @abstractmethod
    def query_daily(
        self,
        sensor_key: str,
        start: datetime,
        end: datetime,
        tenant_key: str,
    ) -> list[AggregatedReading]: ...

    @abstractmethod
    def get_latest(
        self,
        sensor_key: str,
        tenant_key: str,
    ) -> SensorReading | None: ...

    @abstractmethod
    def delete_by_sensor(
        self,
        sensor_key: str,
        tenant_key: str,
    ) -> int: ...

    @abstractmethod
    def delete_by_tenant(self, tenant_key: str) -> int:
        """Delete every raw reading of the tenant (tenant deletion, #1769); returns the count removed.

        Like :meth:`delete_by_sensor`, it removes the tenant's hourly and daily buckets too and refreshes the
        aggregates over the deleted period before it returns, inside the retention of each level (F-16
        acceptance-9): no deleted period stays marked for a later refresh to rebuild other tenants' buckets from.
        """

    @abstractmethod
    def refresh_imported_period(self, first: datetime, last: datetime) -> None:
        """Build the hourly, then the daily buckets over raw rows just imported into ``[first, last]`` (F-16)."""

    @abstractmethod
    def retentions(self, *, now: datetime) -> ReadingRetentions:
        """How long raw rows, hourly and daily buckets are kept, as the effective policies say (F-34)."""

    @abstractmethod
    def require_aggregate_layout(self) -> None:
        """Raise unless the hourly and daily buckets can be written as the tenant import writes them (F-34).

        Both continuous aggregates exist, read only materialised buckets (``materialized_only``), and their
        materialisation tables have exactly the columns and types the import writes. Raises
        :class:`AggregateLayoutError` otherwise — before the import writes any reading (acceptance-5).
        """

    @abstractmethod
    def insert_archived_buckets(self, series: Literal["hourly", "daily"], buckets: list[AggregatedReading]) -> int:
        """Write archived hourly or daily buckets directly as materialised buckets; the number written (F-34).

        A bucket the tenant already has (same instant, sensor and type) is not written again: an archive that
        names one twice yields one bucket.
        """

    @abstractmethod
    def refresh_imported_hourly_period(self, first: datetime, last: datetime) -> None:
        """Build the daily buckets over hourly buckets just written into ``[first, last]`` (F-34).

        Only ``sensor_daily`` is refreshed, over the days of the period; ``sensor_hourly`` is never refreshed
        there — its raw rows are gone or were never imported, a refresh would delete the hourly buckets.
        """

    def stores_readings(self) -> bool:
        """Whether readings written here are kept — ``False`` for the stand-in without a time-series database."""
        return True

    @abstractmethod
    def iter_tenant_readings(self, tenant_key: str, *, page_size: int) -> Generator[list[ArchivedReading]]:
        """Every reading of the tenant still kept — raw rows, then hourly, then daily buckets — page by page.

        The tenant export's read (REQ-056 §8.3, #2138). Bound to the tenant by the query itself:
        only rows whose ``tenant_key`` is *tenant_key* — never a caller-supplied list of series, and
        never the pre-#2076 rows without a tenant key. An empty *tenant_key* raises ``ValueError``
        (on the first ``next``). The caller must exhaust or ``close()`` the generator: it holds a
        database connection while open.
        """

    @abstractmethod
    def is_available(self) -> bool: ...


class AggregateLayoutError(RuntimeError):
    """The continuous aggregates are not laid out as the tenant import writes them (F-34 acceptance-5)."""
