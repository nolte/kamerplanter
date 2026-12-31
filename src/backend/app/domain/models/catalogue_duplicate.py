"""Shared catalogue rows that carry one name, as the platform admin sees and resolves them (F-55, #3393)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.common.enums import SharedCatalogue
from app.domain.engines.catalogue_identity import SpokenPart


class CatalogueDuplicateRow(BaseModel):
    """One of the rows; every value is of a shared row, which all gardens may read."""

    key: str
    #: The name the platform admin can change; ``None`` where the row is resolved by removing it.
    name: str | None = None
    created_at: datetime | None = None
    #: How many catalogue rows hang on it (phases of a lifecycle, entries of a plan); ``None`` where none can.
    dependents: int | None = None
    #: The fields in which the rows differ, with this row's values. References to other rows are left out.
    differences: dict[str, Any] = {}


class CatalogueDuplicateGroup(BaseModel):
    """The shared rows of one catalogue whose natural key is the same."""

    catalogue: SharedCatalogue
    #: The names of the natural key, e.g. species and cultivar.
    label: str
    #: The same names one by one, with the display names the client picks its language from.
    label_parts: list[SpokenPart]
    resolved_by: Literal["rename", "remove"]
    rows: list[CatalogueDuplicateRow]
