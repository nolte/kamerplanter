from datetime import datetime

from pydantic import BaseModel, Field

from app.api.mapping import as_strict_as
from app.common.enums import DataOrigin, DtmReference, PlantTrait, SeedType
from app.domain.models.species import Cultivar


class CultivarCreate(BaseModel):
    """Create/update payload for a cultivar.

    Deliberately carries **no** ``species_key`` (#1114). The parent species is
    the ``{species_key}`` path segment, and the router has always built the model
    from it while discarding any body value — since #1109 the service additionally
    restores the *stored* parent on update. Requiring clients to send a value that
    three layers then ignore made the contract describe a coupling that does not
    exist. Pydantic's default ``extra="ignore"`` keeps a client that still sends
    it working unchanged, so removing the field is not a breaking change; the
    ignoring is pinned by ``test_a_body_claiming_another_species_cannot_re_parent_either``.
    """

    name: str
    breeder: str | None = None
    breeding_year: int | None = None
    traits: list[PlantTrait] = Field(default_factory=list)
    patent_status: str = ""
    seed_type: SeedType | None = None
    days_to_maturity: int | None = Field(default=None, ge=1, le=1095)
    dtm_reference: DtmReference | None = None
    bearing_start_year_min: int | None = Field(default=None, ge=1, le=20)
    bearing_start_year_max: int | None = Field(default=None, ge=1, le=20)
    disease_resistances: list[str] = Field(default_factory=list)
    phase_watering_overrides: dict[str, int] | None = None

    _model_rules = as_strict_as(Cultivar, lambda _: {"species_key": "path"})


class CultivarResponse(BaseModel):
    key: str
    name: str
    species_key: str
    breeder: str | None
    breeding_year: int | None
    traits: list[PlantTrait]
    patent_status: str
    seed_type: SeedType | None = None
    days_to_maturity: int | None
    dtm_reference: DtmReference | None = None
    bearing_start_year_min: int | None = None
    bearing_start_year_max: int | None = None
    disease_resistances: list[str]
    phase_watering_overrides: dict[str, int] | None = None
    origin: DataOrigin = DataOrigin.SYSTEM
    created_at: datetime | None = None
    updated_at: datetime | None = None
