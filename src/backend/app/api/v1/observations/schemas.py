from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.domain.models.observation import reading_metadata_problem


class SensorReadingCreate(BaseModel):
    value: float
    sensor_type: str = Field(min_length=1, max_length=50)
    unit: str | None = Field(default=None, max_length=20)
    source: str = Field(default="manual", max_length=50)
    quality_score: float | None = Field(default=None, ge=0.0, le=1.0)
    raw_value: float | None = None
    metadata: dict[str, Any] | None = None

    @field_validator("metadata")
    @classmethod
    def _fits_the_archive(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        """Every stored reading must fit the tenant archive's reader, or the garden's export fails (F-16)."""
        if value is not None and (problem := reading_metadata_problem(value)) is not None:
            raise ValueError(problem)
        return value


class SensorReadingBatchCreate(BaseModel):
    readings: list[SensorReadingCreate] = Field(..., min_length=1, max_length=1000)


class SensorReadingResponse(BaseModel):
    time: datetime
    sensor_key: str
    sensor_type: str
    value: float
    unit: str | None = None
    source: str
    quality_score: float | None = None
    raw_value: float | None = None
    metadata: dict[str, Any] | None = None


class AggregatedReadingResponse(BaseModel):
    bucket: datetime
    sensor_key: str
    sensor_type: str
    avg_value: float
    min_value: float
    max_value: float
    sample_count: int


class ReadingsListResponse(BaseModel):
    items: list[SensorReadingResponse] | list[AggregatedReadingResponse]
    total: int
    resolution: str


class BatchInsertResponse(BaseModel):
    inserted: int


class TimeseriesStatusResponse(BaseModel):
    available: bool
