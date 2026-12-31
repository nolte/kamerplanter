"""Schemas of the duplicated shared catalogue entries (F-55, #3393)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.common.enums import SharedCatalogue


class CatalogueDuplicateRowResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"key": "1", "name": "Roma", "differences": {"breeder": "A"}}]}
    )

    key: str
    name: str | None = Field(default=None, description="The name to change; null where the entry is removed instead.")
    created_at: datetime | None = None
    dependents: int | None = Field(
        default=None, description="Catalogue entries hanging on this one, e.g. the phases of a lifecycle."
    )
    differences: dict[str, Any] = Field(description="The fields in which the entries differ, with this entry's values.")


class CatalogueDuplicateGroupResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "catalogue": "cultivars",
                    "label": "Solanum lycopersicum / Roma",
                    "resolved_by": "rename",
                    "rows": [
                        {"key": "1", "name": "Roma", "differences": {"breeder": "A"}},
                        {"key": "2", "name": "roma", "differences": {"breeder": "B"}},
                    ],
                }
            ]
        }
    )

    catalogue: SharedCatalogue
    label: str
    resolved_by: Literal["rename", "remove"]
    rows: list[CatalogueDuplicateRowResponse]


class CatalogueEntryRename(BaseModel):
    """The one thing the platform admin changes here."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"name": "Roma (old)"}]})

    name: str = Field(min_length=1, max_length=200)
