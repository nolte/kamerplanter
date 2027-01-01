"""A garden's own climate and light targets for one phase of one species (REQ-003 §3a, #3460).

Only what the garden set is stored; every field left out follows the catalogue
(:class:`~app.domain.models.phase.RequirementProfile`). How the two are laid over each other is decided in one place,
:mod:`app.domain.engines.phase_target_resolver`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, model_validator

#: The targets a garden can set, in display order. Each name is also a field of ``RequirementProfile``.
TARGET_FIELDS: tuple[str, ...] = (
    "light_ppfd_target",
    "photoperiod_hours",
    "temperature_day_c",
    "temperature_night_c",
    "humidity_day_percent",
    "humidity_night_percent",
    "vpd_target_kpa",
    "co2_ppm",
)

#: The two statements about the VPD; a record makes at most one of them.
_VPD_STATEMENTS = frozenset({"vpd_target_kpa", "no_vpd_target"})

#: Longest phase name either phase model allows (``PhaseSequence`` 200, ``PhaseDefinition`` 100).
PHASE_NAME_MAX_LENGTH = 200


class PhaseTargetValues(BaseModel):
    """The values a garden can set, with the limits of what is physically plausible (REQ-003 §3a).

    ``None`` = not set, the catalogue's value applies. The one owner of the limits: the stored record and the request
    body both inherit them.
    """

    light_ppfd_target: int | None = Field(default=None, ge=0, le=2000, description="Light intensity in µmol/m²/s.")
    photoperiod_hours: float | None = Field(default=None, ge=0, le=24, description="Light hours per day.")
    temperature_day_c: float | None = Field(default=None, ge=-10, le=45, description="Day temperature in °C.")
    temperature_night_c: float | None = Field(default=None, ge=-10, le=45, description="Night temperature in °C.")
    humidity_day_percent: int | None = Field(default=None, ge=0, le=100, description="Day humidity in %.")
    humidity_night_percent: int | None = Field(default=None, ge=0, le=100, description="Night humidity in %.")
    vpd_target_kpa: float | None = Field(default=None, ge=0, le=5, description="VPD target in kPa.")
    no_vpd_target: bool | None = Field(
        default=None,
        description="`true` = the garden decided that the phase has no VPD target; not the same as not set.",
    )
    co2_ppm: int | None = Field(default=None, ge=0, le=2000, description="CO2 concentration in ppm.")

    @model_validator(mode="after")
    def _one_vpd_statement(self) -> PhaseTargetValues:
        if self.no_vpd_target and self.vpd_target_kpa is not None:
            raise ValueError("Either a VPD target or 'no VPD target', not both")
        return self


class GardenPhaseTargets(PhaseTargetValues):
    """The stored record: one per garden, species and phase name. It names no account (REQ-025)."""

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str
    species_key: str = Field(min_length=1)
    phase_name: str = Field(min_length=1, max_length=PHASE_NAME_MAX_LENGTH)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @property
    def is_empty(self) -> bool:
        return not self.no_vpd_target and all(getattr(self, name) is None for name in TARGET_FIELDS)

    def with_changes(self, changes: dict[str, Any]) -> GardenPhaseTargets:
        """A validated copy with ``changes`` laid over it; ``None`` resets a field.

        See :func:`vpd_statement_replaced` for the two VPD statements.
        """
        merged = {**self.model_dump(by_alias=True), **vpd_statement_replaced(changes)}
        return GardenPhaseTargets.model_validate(merged)


def unreadable_targets(row: dict[str, Any]) -> frozenset[str]:
    """The targets of a stored row that no longer satisfy their limits, or contradict each other.

    Without them the row is readable again, so a garden can repair it by setting new values.
    """
    stored = {name: row[name] for name in (*TARGET_FIELDS, "no_vpd_target") if row.get(name) is not None}
    broken = {name for name, value in stored.items() if not _is_valid({name: value})}
    if not _is_valid({name: value for name, value in stored.items() if name not in broken}):
        broken |= _VPD_STATEMENTS
    return frozenset(broken)


def _is_valid(values: dict[str, Any]) -> bool:
    try:
        PhaseTargetValues.model_validate(values)
    except ValidationError:
        return False
    return True


def vpd_statement_replaced(changes: dict[str, Any]) -> dict[str, Any]:
    """``changes`` with the VPD statement they replace reset: a number ends "no target", and the other way round.

    The garden states one thing about the VPD, so resetting the number (``None``) resets "no target" as well.
    """
    if "vpd_target_kpa" in changes and "no_vpd_target" not in changes:
        return {**changes, "no_vpd_target": None}
    if changes.get("no_vpd_target"):
        return {"vpd_target_kpa": None, **changes}
    return changes
