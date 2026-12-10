import json
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

#: The longest ``metadata`` of a reading, as the tenant export writes it into ``timeseries/readings.csv``
#: (``json.dumps(..., ensure_ascii=False, sort_keys=True)``): the CSV reader's cell limit
#: (``csv.field_size_limit()``, 131072 characters). The ingest refuses more, so every stored reading fits the
#: archive reader that the export's read-back and the import share (F-16 review).
READING_METADATA_MAX_CHARS = 131_072

#: The deepest nesting of a reading's ``metadata`` — the archive reader's JSON depth limit (``MAX_JSON_DEPTH``).
READING_METADATA_MAX_DEPTH = 32


def reading_metadata_problem(metadata: dict[str, Any]) -> str | None:
    """Why *metadata* cannot travel in a tenant archive, or ``None`` (one check for ingest and archive reader)."""
    text = json.dumps(metadata, ensure_ascii=False, sort_keys=True, default=str)
    if len(text) > READING_METADATA_MAX_CHARS:
        return f"the metadata is longer than {READING_METADATA_MAX_CHARS} characters"
    stack: list[tuple[Any, int]] = [(metadata, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > READING_METADATA_MAX_DEPTH:
            return f"the metadata is nested deeper than {READING_METADATA_MAX_DEPTH}"
        if isinstance(node, dict):
            stack.extend((inner, depth + 1) for inner in node.values())
        elif isinstance(node, list):
            stack.extend((inner, depth + 1) for inner in node)
    return None


class SensorReading(BaseModel):
    """A single time-series sensor reading stored in TimescaleDB."""

    time: datetime
    tenant_key: str
    sensor_key: str
    sensor_type: str
    value: float
    unit: str | None = None
    source: str = "manual"
    quality_score: float | None = Field(default=None, ge=0.0, le=1.0)
    raw_value: float | None = None
    metadata: dict[str, Any] | None = None


class AggregatedReading(BaseModel):
    """Aggregated sensor reading from continuous aggregates."""

    bucket: datetime
    tenant_key: str
    sensor_key: str
    sensor_type: str
    avg_value: float
    min_value: float
    max_value: float
    sample_count: int


class ArchivedReading(BaseModel):
    """One row of a tenant archive's ``timeseries/readings.csv`` (REQ-056 §8.3, #2138).

    ``series`` names where the row comes from: ``raw`` (``sensor_readings``, 90 days), ``hourly``
    (``sensor_hourly``, 2 years) or ``daily`` (``sensor_daily``, 5 years) — what NFR-011 still keeps.
    ``time`` is the raw reading's instant or the aggregate's bucket start. Raw rows carry ``value``
    and the provenance columns, aggregate rows ``avg_value`` … ``sample_count``; the other columns are
    ``None``. The tenant is the archive's, not a column.
    """

    series: Literal["raw", "hourly", "daily"]
    time: datetime
    sensor_key: str
    sensor_type: str
    value: float | None = None
    unit: str | None = None
    source: str | None = None
    quality_score: float | None = None
    raw_value: float | None = None
    metadata: dict[str, Any] | None = None
    avg_value: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    sample_count: int | None = None


class ReadingRetentions(BaseModel):
    """How long each level of the readings is kept on this installation, as its effective policies say (F-34).

    ``raw`` (``sensor_readings``), ``hourly`` (``sensor_hourly``) and ``daily`` (``sensor_daily``); the import
    of a tenant archive lays its cut-offs inside them (REQ-056 §8.4). ``daily`` is ``None`` when it was not read:
    only an archive with daily rows needs it, and a policy on ``sensor_daily`` without a readable age
    (``drop_created_before``) must not fail an import that writes no daily bucket (F-34 review 2, N1).
    """

    model_config = ConfigDict(frozen=True)

    raw: timedelta
    hourly: timedelta
    daily: timedelta | None


class RefreshReach(BaseModel):
    """Where each refresh policy reaches back to now: ``now - start_offset`` of its job (F-34 review 2, N2).

    A run covers the buckets starting at or after it, rounded up to the bucket (measured on TimescaleDB 2.32.2), and
    rebuilds them from the level below — above the invalidation threshold on the next run that covers them, below it
    once any tenant's change marks their period. ``None``: the policy has no start offset and reaches every bucket.
    """

    model_config = ConfigDict(frozen=True)

    hourly: datetime | None
    daily: datetime | None


class PendingRefreshRun(BaseModel):
    """What one catch-up run did with the aggregate refreshes deletes left pending (#3243).

    ``refreshed``: rows whose hourly and daily windows were both refreshed and which are gone now. ``failed``: rows
    a refresh failed on — kept with their windows, one more attempt and the error, for the next run. A row another
    worker holds is neither: that worker reports it.
    """

    model_config = ConfigDict(frozen=True)

    refreshed: int = Field(ge=0)
    failed: int = Field(ge=0)
    #: The run stopped because the readings write lock was taken — a tenant import was writing readings, or another
    #: worker was refreshing a row of the outbox; the rows it did not reach wait for the next run.
    deferred: bool = False
