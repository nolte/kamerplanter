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


class CatalogueNamePartResponse(BaseModel):
    """One name of the entries, as stored and as the catalogue displays it."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"code": "flowering", "display_name": "Flowering", "display_name_de": "Blüte"}],
        }
    )

    code: str
    display_name: str = Field(default="", description="Empty where the catalogue holds none.")
    display_name_de: str = Field(default="", description="Empty where the catalogue holds none.")


class CatalogueDuplicateGroupResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "catalogue": "cultivars",
                    "label": "Solanum lycopersicum / Roma",
                    "label_parts": [{"code": "Solanum lycopersicum"}, {"code": "Roma"}],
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
    label: str = Field(description="The stored names of the entries, joined.")
    label_parts: list[CatalogueNamePartResponse] = Field(description="The same names one by one, to be translated.")
    resolved_by: Literal["rename", "remove"]
    rows: list[CatalogueDuplicateRowResponse]


class CatalogueEntryRename(BaseModel):
    """The one thing the platform admin changes here."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"name": "Roma (old)"}]})

    name: str = Field(min_length=1, max_length=200)
