"""REQ-003 §3a (#3460) — a garden's own climate and light targets (``/t/{slug}/species/{species_key}/phase-targets``).

Every member reads, ``grower`` and ``lead`` change. A reset is a change (``null``), not a delete: the catalogue's value
stays, so it needs no ``lead``. The phase is a query parameter because its name is free text.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.v1.phase_targets.schemas import (
    GardenPhaseTargetsResponse,
    PhaseTargetsUpdate,
    SpeciesPhaseTargetsResponse,
    species_targets_response,
)
from app.common.auth import get_current_tenant, require_permission
from app.common.dependencies import get_phase_target_service
from app.common.openapi_responses import FORBIDDEN_RESPONSE, NOT_FOUND_RESPONSE, UNAUTHORIZED_RESPONSE
from app.core.permissions import Action, ResourceType
from app.domain.models.garden_phase_targets import PHASE_NAME_MAX_LENGTH
from app.domain.models.tenant_context import TenantContext
from app.domain.services.phase_target_service import PhaseTargetService

router = APIRouter(
    prefix="/species/{species_key}/phase-targets",
    tags=["phases"],
    responses={**UNAUTHORIZED_RESPONSE, **FORBIDDEN_RESPONSE, **NOT_FOUND_RESPONSE},
)

SpeciesKey = Annotated[str, Path(description="Document key of the species.")]
PhaseName = Annotated[
    str,
    Query(
        min_length=1,
        max_length=PHASE_NAME_MAX_LENGTH,
        description="Name of the phase, e.g. `vegetative`.",
        examples=["vegetative"],
    ),
]


@router.get("", response_model=SpeciesPhaseTargetsResponse)
def list_own_phase_targets(
    species_key: SpeciesKey,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PhaseTargetService = Depends(get_phase_target_service),
) -> SpeciesPhaseTargetsResponse:
    """The phases of the species the garden set own targets for, those of a phase that no longer exists included."""
    listed = service.list_own_targets(species_key, tenant_key=ctx.tenant_key)
    return SpeciesPhaseTargetsResponse(phases=[species_targets_response(targets) for targets in listed])


@router.get("/phase", response_model=GardenPhaseTargetsResponse)
def get_phase_targets(
    species_key: SpeciesKey,
    phase_name: PhaseName,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PhaseTargetService = Depends(get_phase_target_service),
) -> GardenPhaseTargetsResponse:
    """The targets of one phase: per field the value that applies, the catalogue's value and the origin."""
    return species_targets_response(service.get_targets(species_key, phase_name, tenant_key=ctx.tenant_key))


@router.patch("/phase", response_model=GardenPhaseTargetsResponse)
def change_phase_targets(
    species_key: SpeciesKey,
    phase_name: PhaseName,
    body: PhaseTargetsUpdate,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANT, Action.UPDATE)),
    service: PhaseTargetService = Depends(get_phase_target_service),
) -> GardenPhaseTargetsResponse:
    """Set or reset own targets for all plants of the species in this phase, in this garden only.

    `null` resets a field to the catalogue. `no_vpd_target: true` states that the phase has no VPD target. 422 when the
    night would not be cooler than the day, with both values. A value far from the catalogue's is stored; `notes` says
    so.
    """
    changes = body.model_dump(exclude_unset=True)
    if changes.get("no_vpd_target") is False:
        changes["no_vpd_target"] = None
    targets = service.change_targets(species_key, phase_name, changes, tenant_key=ctx.tenant_key)
    return species_targets_response(targets)
