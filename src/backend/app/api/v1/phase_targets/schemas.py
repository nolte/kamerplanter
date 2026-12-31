from pydantic import BaseModel, ConfigDict, Field

from app.domain.engines.phase_target_resolver import (
    ResolvedPhaseTargets,
    TargetNoteCode,
    TargetSource,
)
from app.domain.models.garden_phase_targets import TARGET_FIELDS, PhaseTargetValues
from app.domain.services.phase_target_service import SpeciesPhaseTargets


class PhaseTargetsUpdate(PhaseTargetValues):
    """The own targets to change. A field left out keeps its state, `null` resets it to the catalogue."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"photoperiod_hours": 16, "vpd_target_kpa": 1.1, "co2_ppm": None}]},
    )


class PhaseTargetResponse(BaseModel):
    """One target as it applies in the garden."""

    value: float | None = Field(description="The value that applies; `null` = there is no target.", examples=[16])
    catalogue_value: float | None = Field(description="The catalogue's value; `null` = it states none.", examples=[18])
    source: TargetSource = Field(
        description="`garden` = own value, `catalogue`, `climate` = the VPD the garden's own temperature or humidity "
        "gives because it is lower than the catalogue's target, `none` = nobody states one."
    )


class PhaseTargetSetResponse(BaseModel):
    light_ppfd_target: PhaseTargetResponse
    photoperiod_hours: PhaseTargetResponse
    temperature_day_c: PhaseTargetResponse
    temperature_night_c: PhaseTargetResponse
    humidity_day_percent: PhaseTargetResponse
    humidity_night_percent: PhaseTargetResponse
    vpd_target_kpa: PhaseTargetResponse = Field(
        description="`value: null` with `source: garden` = the garden decided that the phase has no VPD target."
    )
    co2_ppm: PhaseTargetResponse

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    **{
                        name: {"value": value, "catalogue_value": value, "source": "catalogue"}
                        for name, value in {
                            "light_ppfd_target": 400,
                            "temperature_day_c": 24,
                            "temperature_night_c": 19,
                            "humidity_day_percent": 60,
                            "humidity_night_percent": 65,
                            "vpd_target_kpa": 1.1,
                            "co2_ppm": None,
                        }.items()
                    },
                    "photoperiod_hours": {"value": 16, "catalogue_value": 18, "source": "garden"},
                }
            ]
        }
    )


class PhaseTargetNoteResponse(BaseModel):
    """A note about the targets; nothing was refused."""

    code: TargetNoteCode = Field(
        description="`far_from_catalogue`: `value` is the own, `reference_value` the catalogue's value. "
        "`night_not_cooler`: `value` is the night, `reference_value` the day; the catalogue changed, or two members "
        "changed one of them at the same time. "
        "`vpd_mismatch`: `value` is the VPD target, `reference_value` the VPD of the day climate.",
        examples=["vpd_mismatch"],
    )
    field: str = Field(examples=["vpd_target_kpa"])
    value: float = Field(examples=[1.4])
    reference_value: float = Field(examples=[1.04])
    matching_humidity_percent: int | None = Field(
        default=None,
        description="`vpd_mismatch` only: the day humidity that reaches the target; `null` = none does.",
        examples=[53],
    )


class GardenPhaseTargetsResponse(BaseModel):
    """The climate and light targets of one phase of a species as they apply in the garden."""

    species_key: str = Field(examples=["solanum-lycopersicum"])
    phase_name: str = Field(examples=["vegetative"])
    phase_exists: bool = Field(
        description="`false` = the species no longer has the phase: own values have no effect and can only be reset."
    )
    has_catalogue_profile: bool = Field(
        description="`false` = the catalogue has no, or no unambiguous, value for this phase."
    )
    has_own_values: bool = Field(description="Whether the garden set at least one target.")
    targets: PhaseTargetSetResponse
    notes: list[PhaseTargetNoteResponse]


class SpeciesPhaseTargetsResponse(BaseModel):
    """Every phase of a species the garden set own targets for."""

    phases: list[GardenPhaseTargetsResponse] = Field(
        examples=[
            [
                {
                    "species_key": "solanum-lycopersicum",
                    "phase_name": "vegetative",
                    "phase_exists": True,
                    "has_catalogue_profile": True,
                    "has_own_values": True,
                    "targets": {"photoperiod_hours": {"value": 16, "catalogue_value": 18, "source": "garden"}},
                    "notes": [],
                }
            ]
        ]
    )


def targets_response(
    resolved: ResolvedPhaseTargets, *, species_key: str, phase_name: str, phase_exists: bool
) -> GardenPhaseTargetsResponse:
    return GardenPhaseTargetsResponse(
        species_key=species_key,
        phase_name=phase_name,
        phase_exists=phase_exists,
        has_catalogue_profile=resolved.requirement is not None,
        has_own_values=resolved.own is not None and not resolved.own.is_empty,
        targets=PhaseTargetSetResponse(
            **{
                name: PhaseTargetResponse(
                    value=resolved.targets[name].value,
                    catalogue_value=resolved.targets[name].catalogue_value,
                    source=resolved.targets[name].source,
                )
                for name in TARGET_FIELDS
            }
        ),
        notes=[PhaseTargetNoteResponse.model_validate(note, from_attributes=True) for note in resolved.notes],
    )


def species_targets_response(targets: SpeciesPhaseTargets) -> GardenPhaseTargetsResponse:
    return targets_response(
        targets.resolved,
        species_key=targets.species_key,
        phase_name=targets.phase_name,
        phase_exists=targets.phase_exists,
    )
