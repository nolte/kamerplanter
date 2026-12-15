from abc import ABC, abstractmethod
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal

from app.domain.models.observation import (
    AggregatedReading,
    ArchivedReading,
    PendingRefreshRun,
    ReadingRetentions,
    RefreshReach,
    SensorReading,
)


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
    ) -> int:
        """Delete one sensor's raw readings and its hourly and daily buckets; returns the raw rows removed.

        The refresh of the deleted period (F-16 acceptance-9) is recorded durably with the delete and run by
        :meth:`process_pending_refreshes` (#3243) — the call does not wait for it.
        """

    @abstractmethod
    def delete_by_tenant(
        self, tenant_key: str, *, abandoned_import: bool, stop_on: tuple[type[BaseException], ...] = ()
    ) -> int:
        """Delete every raw reading of the tenant (tenant deletion, #1769); returns the count removed.

        Like :meth:`delete_by_sensor`, it removes the tenant's hourly and daily buckets too and records, in the same
        transaction, the refresh of the aggregates over the deleted period inside the retention of each level (F-16
        acceptance-9, #3243): no deleted period stays marked for a later refresh to rebuild other tenants' buckets
        from, also when the refresh fails — it is retried by :meth:`process_pending_refreshes`. A tenant deletion
        does not wait for it. *abandoned_import* — the half tenant of a failed import: the refresh starts no earlier
        than that import's own refresh would (its cut-offs, F-34 review 2, SF2), the marks before them stay open, as
        after a successful import; and it runs before the call returns (a failure leaves it to the catch-up), so a
        next import into the same period does not race it. An exception of *stop_on* (the calling task's soft time
        limit) during that refresh is handled as in :meth:`process_pending_refreshes` — the statement cancelled, an
        interruption counted on the row, not a failed attempt — and re-raised; the delete and its row are committed
        by then, the catch-up takes the row.
        """

    @abstractmethod
    def process_pending_refreshes(
        self, *, limit: int, stop_on: tuple[type[BaseException], ...] = ()
    ) -> PendingRefreshRun:
        """Run up to *limit* refreshes the deletes left pending; safe beside a second worker (#3243).

        Rows never tried first, then the one tried longest ago. A refreshed row is removed; a failed one keeps its
        windows with one more attempt, its time and its error. Never refreshes while :meth:`writing_readings` is held
        anywhere, nor beside another worker's refresh: the run ends ``deferred``. An exception of *stop_on* (the
        task's soft time limit) cancels the running statement, counts an interruption on the row — not a failed
        attempt — and is re-raised.
        """

    @abstractmethod
    def writing_readings(self, *, beat: Callable[[], object]) -> AbstractContextManager[ReadingsWriteLock]:
        """Hold off every pending refresh and every other import while one tenant import writes readings (#3243).

        A refresh between two pages of an import — a pending one, or another import's own — builds an hour from part
        of its raw rows, and the import's archived bucket for it is then skipped (measured). The lock is exclusive:
        imports write their readings one after another. Waiting for it calls *beat* (the run's heartbeat) and ends
        with :class:`ReadingsWriteLockError` after a bound; the held lock is checked with
        :meth:`ReadingsWriteLock.verify` and once more on leaving.
        """

    @abstractmethod
    def refresh_imported_periods(
        self, *, hourly: tuple[datetime, datetime] | None, daily: tuple[datetime, datetime] | None
    ) -> None:
        """Build ``sensor_hourly`` over the hours of *hourly*, then ``sensor_daily`` over the days of *daily* (F-34).

        Each ``(first, last)`` is inclusive; ``None`` refreshes nothing at that level. The tenant import passes only
        periods from its cut-offs on (``tenant_readings_engine``): a refresh before them would rebuild other tenants'
        buckets from a level whose rows the retention removed, and delete them.
        """

    @abstractmethod
    def retentions(self, *, now: datetime, with_daily: bool) -> ReadingRetentions:
        """How long raw rows, hourly and — *with_daily* — daily buckets are kept, as the effective policies say."""

    @abstractmethod
    def refresh_reach(self, *, now: datetime) -> RefreshReach:
        """Where each refresh policy reaches back to now (``now - start_offset``, F-34 review 2, N2)."""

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


class ReadingsWriteLockError(RuntimeError):
    """The readings write lock of a tenant import could not be taken in time, or was lost while it wrote (#3243)."""


class ReadingsWriteLock(ABC):
    """The held readings write lock of one tenant import's readings phase (#3243)."""

    @abstractmethod
    def verify(self) -> None:
        """Raise :class:`ReadingsWriteLockError` unless the lock is still held (its session still alive)."""
