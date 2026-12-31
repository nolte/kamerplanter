from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app.api.mapping import to_response
from app.api.v1.phase_targets.schemas import targets_response
from app.api.v1.phases.schemas import (
    CurrentPhaseResponse,
    PhaseHistoryDateUpdate,
    PhaseHistoryResponse,
    PhaseTargetsResponse,
    TransitionRequest,
)
from app.api.v1.plant_instances.schemas import PlantResponse
from app.api.v1.profiles.mapping import nutrient_response_with_guidance
from app.api.v1.profiles.schemas import RequirementProfileResponse
from app.common.auth import get_active_tenant_context, get_current_user, require_active_tenant_role
from app.common.dependencies import get_phase_service, get_plant_instance_service
from app.common.enums import TenantRole
from app.common.openapi_responses import (
    CONFLICT_RESPONSE,
    FORBIDDEN_RESPONSE,
    NOT_FOUND_RESPONSE,
    UNAUTHORIZED_RESPONSE,
)
from app.common.plant_ownership import require_owned_plant
from app.domain.models.tenant_context import TenantContext
from app.domain.services.phase_service import PhaseService
from app.domain.services.plant_instance_service import PlantInstanceService

# GATED ON PLANT OWNERSHIP, AT THE ROUTER (#1402 group C).
#
# Every operation here takes a plant key from the path and, until this, handed it
# to a by-key lookup with no tenant anywhere: `PhaseService.transition_phase` took
# no `tenant_key` (it does since #3404), and resolution ended in `BaseArangoRepository.get_or_raise`. Any
# authenticated caller could transition another tenant's plant — `force: true`
# included, firing the post-transition callbacks — read its phase history, edit a
# history entry's dates, or delete one.
#
# All FIVE operations, not the two #1402 names: the reads leak another tenant's
# phase history just as the writes change it.
#
# On the router rather than per handler, because eleven signatures across two
# routers is the opt-in drift this repository keeps paying for. See
# `app/common/plant_ownership.py`.
router = APIRouter(
    prefix="/plant-instances/{plant_key}/phases",
    tags=["phases"],
    dependencies=[Depends(get_current_user), Depends(require_owned_plant)],
    responses={**UNAUTHORIZED_RESPONSE, **NOT_FOUND_RESPONSE},
)


@router.get("/current", response_model=CurrentPhaseResponse)
def get_current_phase(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    service: PhaseService = Depends(get_phase_service),
):
    """Return the plant instance's current phase snapshot."""
    result = service.get_current_phase(plant_key)
    return CurrentPhaseResponse(**result)


@router.get("/current/targets", response_model=PhaseTargetsResponse)
def get_current_phase_targets(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    service: PhaseService = Depends(get_phase_service),
    ctx: TenantContext = Depends(get_active_tenant_context),
) -> PhaseTargetsResponse:
    """Return the climate and nutrient targets for the plant's current phase, the garden's own values applied.

    A plant on a phase sequence gets the targets of its species' growth phase of the same name, if exactly one has it.
    Without an unambiguous phase or without a stored profile the fields are `null`: the catalogue has no value.
    """
    targets = service.get_plant_phase_targets(plant_key, tenant_key=ctx.tenant_key)
    return PhaseTargetsResponse(
        phase=targets.phase_name,
        phase_key=targets.phase_key,
        growth_phase_key=targets.growth_phase.key if targets.growth_phase else None,
        requirement_profile=to_response(targets.requirement, RequirementProfileResponse)
        if targets.requirement
        else None,
        climate=targets_response(
            targets.climate,
            species_key=targets.species_key,
            phase_name=targets.phase_name,
            phase_exists=targets.phase_exists,
        )
        if targets.climate
        else None,
        nutrient_profile=nutrient_response_with_guidance(targets.nutrient) if targets.nutrient else None,
    )


@router.post(
    "/transition",
    response_model=PlantResponse,
    dependencies=[Depends(require_active_tenant_role(TenantRole.GROWER))],
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE},
)
def transition_phase(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    body: TransitionRequest,
    service: PhaseService = Depends(get_phase_service),
    plant_service: PlantInstanceService = Depends(get_plant_instance_service),
    ctx: TenantContext = Depends(get_active_tenant_context),
):
    """Transition a plant instance to a target phase.

    A plant of an active planting run changes phase with its run: 409 `phase.run_owned`, also with `force`.
    `details[0]` carries `run_key`, `plant_key` and `remediation`. Premature bolting is the exception (REQ-003 E6).
    """
    plant = service.transition_phase(
        plant_key,
        body.target_phase_key,
        body.reason,
        tenant_key=ctx.tenant_key,
        force=body.force,
        actor_user_key=ctx.user_key,
    )
    phase_name = plant_service.resolve_phase_name(plant.current_phase_key or "")
    return to_response(plant, PlantResponse, current_phase=phase_name)


@router.get("/history", response_model=list[PhaseHistoryResponse])
def get_phase_history(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    include_undone: Annotated[
        bool, Query(description="Also list the entries of an undone planting-run transition (`undone_at` is set).")
    ] = False,
    service: PhaseService = Depends(get_phase_service),
):
    """List the plant instance's phase-transition history."""
    history = service.get_phase_history(plant_key, include_undone=include_undone)
    return [to_response(h, PhaseHistoryResponse) for h in history]


@router.patch(
    "/history/{history_key}",
    response_model=PhaseHistoryResponse,
    dependencies=[Depends(require_active_tenant_role(TenantRole.GROWER))],
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE},
)
def update_phase_history_dates(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    history_key: Annotated[str, Path(description="Document key of the phase-history entry.")],
    body: PhaseHistoryDateUpdate,
    service: PhaseService = Depends(get_phase_service),
    ctx: TenantContext = Depends(get_active_tenant_context),
):
    """Adjust the entered/exited dates of a phase-history entry."""
    if body.entered_at is None and body.exited_at is None:
        raise HTTPException(status_code=422, detail="At least one of entered_at or exited_at must be provided")
    try:
        h = service.update_phase_history_dates(
            plant_key, history_key, body.entered_at, body.exited_at, tenant_key=ctx.tenant_key
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return to_response(h, PhaseHistoryResponse)


@router.delete(
    "/history/{history_key}",
    status_code=204,
    dependencies=[Depends(require_active_tenant_role(TenantRole.LEAD))],
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE},
)
def delete_phase_history(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    history_key: Annotated[str, Path(description="Document key of the phase-history entry.")],
    service: PhaseService = Depends(get_phase_service),
    ctx: TenantContext = Depends(get_active_tenant_context),
):
    """Delete a phase-history entry of a plant instance."""
    try:
        service.delete_phase_history(plant_key, history_key, tenant_key=ctx.tenant_key)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
