from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app.api.mapping import to_response
from app.api.v1.plant_instances.row_labels import PlantRowLabels
from app.api.v1.plant_instances.schemas import (
    ActiveChannelResponse,
    CurrentDosagesResponse,
    NoCurrentDosagesResponse,
)
from app.api.v1.planting_runs.diary_schemas import (
    DiaryEntryCreateRequest,
    DiaryEntryResponse,
    DiaryEntryUpdateRequest,
    RunDiaryEntryResponse,
    diary_entry_response_for_caller,
)
from app.api.v1.planting_runs.schemas import (
    AdoptPlantsRequest,
    AdoptPlantsResponse,
    BatchCreatePlantsRequest,
    BatchCreatePlantsResponse,
    BatchRemoveRequest,
    BatchRemoveResponse,
    BatchUpdatePhaseDatesRequest,
    BatchUpdatePhaseDatesResponse,
    ContainerVolumeWarningResponse,
    DetachPlantRequest,
    DetachPlantResponse,
    EntryCreate,
    EntryResponse,
    EntryUpdate,
    MixedCultureCreate,
    MixedCultureResponse,
    MixedCultureRunCreate,
    NutrientPlanAssignRequest,
    NutrientPlanAssignResponse,
    PhaseSummary,
    PlanSlotsRequest,
    PlanSlotsResponse,
    PlantingRunCreate,
    PlantingRunResponse,
    PlantingRunUpdate,
    PlantInRunResponse,
    ReservedSlotResponse,
    RunPhaseUndoResponse,
    RunPhaseUndoStatusResponse,
    RunTransitionRequest,
    RunTransitionResponse,
    WateringScheduleCalendarResponse,
)
from app.common.auth import get_current_tenant, require_permission, require_tenant_role
from app.common.dependencies import (
    get_nutrient_plan_service,
    get_plant_diary_service,
    get_plant_instance_service,
    get_planting_reservation_service,
    get_planting_run_service,
    get_run_phase_undo_service,
    get_species_repo,
)
from app.common.enums import PlantingRunStatus, PlantingRunType, TenantRole
from app.common.exceptions import NotFoundError
from app.common.openapi_responses import (
    CONFLICT_RESPONSE,
    FORBIDDEN_RESPONSE,
    NOT_FOUND_RESPONSE,
    VALIDATION_RESPONSE,
    ErrorResponse,
)
from app.common.pagination import PaginationParams, get_pagination
from app.core.permissions import Action, ResourceType
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.models.plant_diary_entry import PlantDiaryEntry
from app.domain.models.planting_reservation import MixedRunDraft
from app.domain.models.planting_run import PlantingRun, PlantingRunEntry
from app.domain.models.tenant_context import TenantContext
from app.domain.services.nutrient_plan_service import NutrientPlanService
from app.domain.services.plant_diary_service import PlantDiaryService
from app.domain.services.plant_instance_service import PlantInstanceService
from app.domain.services.planting_reservation_service import PlantingReservationService
from app.domain.services.planting_run_service import PlantingRunService
from app.domain.services.run_phase_undo_service import RunPhaseUndoService
from app.domain.services.species_visibility import readable_cultivar, readable_species

router = APIRouter(prefix="/planting-runs", tags=["planting-runs"], responses=NOT_FOUND_RESPONSE)


def _run_response(r: PlantingRun, phase_summary: dict | None = None) -> PlantingRunResponse:
    ps = PhaseSummary(**phase_summary) if phase_summary else None
    return to_response(r, PlantingRunResponse, phase_summary=ps)


def _entry_response(e: PlantingRunEntry) -> EntryResponse:
    return to_response(e, EntryResponse)


@router.get("", response_model=list[PlantingRunResponse])
def list_runs(
    pagination: PaginationParams = Depends(get_pagination),
    status: str | None = Query(default=None, description="Filter by planting-run status."),
    run_type: str | None = Query(default=None, description="Filter by planting-run type."),
    location_key: str | None = Query(default=None, description="Filter by location key."),
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """List the tenant's planting runs (paginated), optionally filtered."""
    filters: dict[str, str] = {}
    if status:
        filters["status"] = status
    if run_type:
        filters["run_type"] = run_type
    if location_key:
        filters["location_key"] = location_key
    items = service.list_runs_window(pagination.offset, pagination.limit, filters or None, tenant_key=ctx.tenant_key)
    active_keys = [r.key for r in items if r.key and r.status != PlantingRunStatus.PLANNED]
    summaries = service.get_batch_phase_summaries(active_keys) if active_keys else {}
    return [_run_response(r, summaries.get(r.key)) for r in items]


@router.post("", response_model=PlantingRunResponse, status_code=201)
def create_run(
    body: PlantingRunCreate,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.CREATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Create a planting run for the tenant, optionally with initial entries."""
    run = PlantingRun(**body.model_dump(exclude={"entries"}), tenant_key=ctx.tenant_key)
    entries = None
    if body.entries:
        entries = [PlantingRunEntry(**e.model_dump()) for e in body.entries]
    created = service.create_run(run, entries, tenant_key=ctx.tenant_key)
    return _run_response(created)


def _mixed_draft(body: MixedCultureCreate, item: MixedCultureRunCreate, tenant_key: str) -> MixedRunDraft:
    """One run of the request as the service takes it; the tenant is the caller's, never the body's."""
    entry: EntryCreate = item.entry
    return MixedRunDraft(
        run=PlantingRun(
            name=item.name,
            run_type=PlantingRunType.MONOCULTURE,
            location_key=body.location_key,
            planned_start_date=body.planned_start_date,
            planned_from=body.planned_from,
            planned_until=body.planned_until,
            plan_role=body.plan_role,
            rotation_override_reason=body.rotation_override_reason,
            source=body.source,
            notes=item.notes,
            tenant_key=tenant_key,
        ),
        entry=PlantingRunEntry(**dict(entry)),
        free_points=tuple((x, y) for x, y in item.free_points),
        container_volume_l=item.container_volume_l,
    )


#: The 422s of ``POST /mixed-culture`` by ``error_code`` (SCR-006), so a generated client sees the overlap code.
_MIXED_CULTURE_VALIDATION_RESPONSE: dict[int | str, dict[str, Any]] = {
    422: {
        "model": ErrorResponse,
        "description": (
            "`layout.row_assignment_overlap`: two entries with a row layout (`grid`, `rows`, `triangular`) claim "
            "the same row; `details[0].conflicts` lists at most 20 pairs as `{runs: [i, j], rows, rows_total}` "
            "(at most 50 rows each), `details[0].pairs_total` and `details[0].truncated` say what was cut. "
            "`layout.spacing_required`, `layout.too_many_positions`, `plan.quota_exceeded`: an entry's layout "
            "cannot be computed or breaks a limit. `VALIDATION_ERROR`: the body is invalid, or a species or "
            "cultivar is unknown or another tenant's (`reference.not_found`)."
        ),
    },
}


@router.post(
    "/mixed-culture",
    response_model=MixedCultureResponse,
    status_code=201,
    responses={**FORBIDDEN_RESPONSE, **NOT_FOUND_RESPONSE, **CONFLICT_RESPONSE, **_MIXED_CULTURE_VALIDATION_RESPONSE},
)
def create_mixed_culture(
    body: MixedCultureCreate,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.CREATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
) -> MixedCultureResponse:
    """Create the per-species runs of a mixed culture on one bed in one transaction (#2463).

    Either every run (with its entry, layout slots and reservations) is created or none is: a refusal leaves
    nothing behind, so the caller needs no rollback (and no lead role to take one back). The bed's layout is
    computed for all entries together. Runs are `planned`, `monoculture`, one entry each.

    Every row belongs to one entry (GP-FR-070): two entries with a row layout whose `row_assignment` sets
    overlap answer `422 layout.row_assignment_overlap` before anything is computed or written. The row index
    (0-based) refers to the entry's own row grid; entries with different row spacing, direction or margins can
    still place plants close together although their index sets are disjoint.

    `warnings` lists the runs whose `container_volume_l` lies below the lower value of their species'
    `recommended_container_volume_l` (W-016.5, `container.volume_below_recommendation`); they are created anyway.
    A bed whose `irrigation_system` is `hydro` or `nft` gets no pot warning (the roots grow in the solution). The
    warnings never fail the request: the runs are stored first, a failure while reading them answers `warnings: []`.
    """
    drafts = [_mixed_draft(body, item, ctx.tenant_key) for item in body.runs]
    created = service.create_mixed_culture(body.location_key, drafts, tenant_key=ctx.tenant_key, role=ctx.role)
    warnings = service.container_volume_warnings(body.location_key, drafts, tenant_key=ctx.tenant_key)
    return MixedCultureResponse(
        runs=[_run_response(run) for run in created],
        warnings=[
            ContainerVolumeWarningResponse(
                run_index=warning.run_index,
                species_key=warning.species_key,
                container_volume_l=warning.container_volume_l,
                recommended_container_volume_l=warning.recommended_l,
            )
            for warning in warnings
        ],
    )


@router.get("/{key}", response_model=PlantingRunResponse)
def get_run(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    undo_service: RunPhaseUndoService = Depends(get_run_phase_undo_service),
):
    """Return a single planting run by key, with its phase summary and whether its last phase change can be undone."""
    r = service.get_run(key, tenant_key=ctx.tenant_key)
    if r.status == PlantingRunStatus.PLANNED:
        return _run_response(r)
    undo = undo_service.status(key, tenant_key=ctx.tenant_key)
    response = _run_response(r, service.get_phase_summary(key))
    return response.model_copy(update={"phase_undo": RunPhaseUndoStatusResponse(**undo.model_dump())})


@router.put("/{key}", response_model=PlantingRunResponse)
def update_run(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: PlantingRunUpdate,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Update a planting run."""
    data = body.model_dump(exclude_none=True)
    updated = service.update_run(key, data, tenant_key=ctx.tenant_key)
    return _run_response(updated)


@router.delete("/{key}", status_code=204)
def delete_run(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.DELETE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Delete a planting run."""
    service.delete_run(key, tenant_key=ctx.tenant_key)


@router.get("/{key}/entries", response_model=list[EntryResponse])
def list_entries(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """List a planting run's entries."""
    service.get_run(key, tenant_key=ctx.tenant_key)
    entries = service.list_entries(key)
    return [_entry_response(e) for e in entries]


@router.post("/{key}/entries", response_model=EntryResponse, status_code=201)
def add_entry(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: EntryCreate,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.CREATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Add an entry to a planting run."""
    entry = PlantingRunEntry(**body.model_dump())
    created = service.add_entry(key, entry, tenant_key=ctx.tenant_key)
    return _entry_response(created)


@router.put("/{key}/entries/{entry_key}", response_model=EntryResponse)
def update_entry(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    entry_key: Annotated[str, Path(description="Document key of the planting-run entry.")],
    body: EntryUpdate,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Partially update a planting-run entry."""
    # Partial update: only fields explicitly sent by the client are applied.
    # ``exclude_unset`` (not ``exclude_none``) keeps an explicit ``null`` for a
    # nullable field distinguishable from "not sent" — the service merges the
    # patch onto the persisted entry and re-validates required fields.
    data = body.model_dump(exclude_unset=True)
    updated = service.update_entry(key, entry_key, data, tenant_key=ctx.tenant_key)
    return _entry_response(updated)


@router.delete("/{key}/entries/{entry_key}", status_code=204)
def delete_entry(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    entry_key: Annotated[str, Path(description="Document key of the planting-run entry.")],
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.DELETE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Delete a planting-run entry."""
    service.delete_entry(key, entry_key, tenant_key=ctx.tenant_key)


@router.post(
    "/{key}/create-plants", response_model=BatchCreatePlantsResponse, status_code=201, responses=CONFLICT_RESPONSE
)
def batch_create_plants(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: BatchCreatePlantsRequest | None = None,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANT, Action.CREATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Create plant instances in bulk from a planting run's entries (GP-API-023).

    With `assign_to_slots` (the default) the plants stand on the slots the run reserved, per entry in
    `sequence` order, and on free slots of the bed after that; slots left over stay reserved.
    """
    options = body or BatchCreatePlantsRequest()
    result = service.create_plants(
        key, tenant_key=ctx.tenant_key, assign_to_slots=options.assign_to_slots, planted_on=options.planted_on
    )
    return BatchCreatePlantsResponse(**result)


@router.post(
    "/{key}/plan-slots",
    response_model=PlanSlotsResponse,
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE, **VALIDATION_RESPONSE},
)
def plan_slots(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: PlanSlotsRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingReservationService = Depends(get_planting_reservation_service),
) -> PlanSlotsResponse:
    """Set or replace the run's reservation of slots for one entry (GP-API-021, GP-FR-065).

    `slot_keys` must be slots of the run's bed (422 `reference.not_found` otherwise). A slot another run reserves
    in an overlapping time window, or where a plant stands whose run ends after `planned_from`, is 409
    `slot.already_planned {conflicting_run_key, overlap_from, overlap_until}` (V-08); several runs may share a
    slot at disjoint times. An empty list releases the entry's reservation.
    """
    planned = service.plan_slots(
        key, tenant_key=ctx.tenant_key, role=ctx.role, entry_key=body.entry_key, slot_keys=body.slot_keys
    )
    return PlanSlotsResponse(
        run_key=planned.run_key,
        entry_key=planned.entry_key,
        planned_from=planned.planned_from,
        planned_until=planned.planned_until,
        slots=[ReservedSlotResponse(slot_key=slot_key, sequence=sequence) for slot_key, sequence in planned.slots],
    )


@router.delete(
    "/{key}/plan-slots/{slot_key}",
    status_code=204,
    responses={**FORBIDDEN_RESPONSE},
)
def release_plan_slot(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    slot_key: Annotated[str, Path(description="Document key of the reserved slot.")],
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingReservationService = Depends(get_planting_reservation_service),
) -> None:
    """Release one reserved slot (GP-API-022). A grower may while the run is `planned`; afterwards the lead (SR-010)."""
    service.release_slot(key, slot_key, tenant_key=ctx.tenant_key, role=ctx.role)


@router.post("/{key}/adopt-plants", response_model=AdoptPlantsResponse, responses=CONFLICT_RESPONSE)
def adopt_plants(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: AdoptPlantsRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Attach existing plant instances to a planting run."""
    result = service.adopt_plants(key, body.plant_keys, tenant_key=ctx.tenant_key)
    return AdoptPlantsResponse(**result)


@router.get("/{key}/phase-timeline")
def get_phase_timeline(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    species_repo: ISpeciesRepository = Depends(get_species_repo),
):
    """Return the per-species phase timeline for a planting run."""
    service.get_run(key, tenant_key=ctx.tenant_key)
    timelines = service.get_phase_timeline(key)
    for tl in timelines:
        sp = readable_species(species_repo, tl["species_key"], ctx.tenant_key)
        if sp:
            tl["species_name"] = sp.scientific_name
    return timelines


@router.post("/{key}/transition", response_model=RunTransitionResponse, responses=CONFLICT_RESPONSE)
def transition_run(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: RunTransitionRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Move a planting run and its plants to a target phase; `skipped` names the plants that stayed."""
    result = service.transition(
        key, body.target_phase_key, body.target_phase_name, tenant_key=ctx.tenant_key, actor_user_key=ctx.user_key
    )
    return RunTransitionResponse(**result)


@router.post(
    "/{key}/phase-transitions/undo",
    response_model=RunPhaseUndoResponse,
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE, **VALIDATION_RESPONSE},
)
def undo_run_transition(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    ctx: TenantContext = Depends(require_tenant_role(TenantRole.LEAD)),
    service: RunPhaseUndoService = Depends(get_run_phase_undo_service),
) -> RunPhaseUndoResponse:
    """Undo the last phase change of a planting run within 24 hours (role `lead`).

    The run and the plants it moved continue the previous phase with its original start; the history keeps the undone
    entries. 422 `run.undo_<reason>` when it cannot be undone, with nothing changed.
    """
    return to_response(service.undo(key, tenant_key=ctx.tenant_key, user_key=ctx.user_key), RunPhaseUndoResponse)


@router.patch(
    "/{key}/batch-update-phase-dates", response_model=BatchUpdatePhaseDatesResponse, responses=CONFLICT_RESPONSE
)
def batch_update_phase_dates(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: BatchUpdatePhaseDatesRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Bulk-update the entered/exited dates for a phase across a planting run."""
    if body.entered_at is None and body.exited_at is None:
        raise HTTPException(status_code=422, detail="At least one of entered_at or exited_at must be provided")
    try:
        result = service.batch_update_phase_dates(
            key, body.phase_key, body.entered_at, body.exited_at, tenant_key=ctx.tenant_key
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return BatchUpdatePhaseDatesResponse(**result)


@router.post("/{key}/batch-remove", response_model=BatchRemoveResponse, responses=CONFLICT_RESPONSE)
def batch_remove(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: BatchRemoveRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Bulk-remove the plants of a planting run with a shared reason."""
    result = service.batch_remove(key, body.reason, body.target_status, tenant_key=ctx.tenant_key)
    return BatchRemoveResponse(**result)


@router.get("/{key}/plants", response_model=list[PlantInRunResponse])
def list_plants(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    include_detached: bool = Query(False, description="Include plants previously detached from the run."),
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    species_repo: ISpeciesRepository = Depends(get_species_repo),
):
    """List the plants belonging to a planting run."""
    service.get_run(key, tenant_key=ctx.tenant_key)
    plants = service.get_plants(key, include_detached)

    # Resolve denormalized species/cultivar labels once per distinct key (#3032).
    # #2082: a legacy plant may carry another tenant's private species key — it
    # resolves to None through ``readable_species``, and a private cultivar key
    # likewise through ``readable_cultivar`` (#3015). Phase names are not resolved
    # here; ``current_phase`` comes from the run's plant rows as before.
    labels = PlantRowLabels(
        resolve_species=lambda species_key: readable_species(species_repo, species_key, ctx.tenant_key),
        resolve_cultivar=lambda cultivar_key: readable_cultivar(species_repo, cultivar_key, ctx.tenant_key),
    )

    return [
        PlantInRunResponse(
            key=p.get("_key", ""),
            instance_id=p.get("instance_id", ""),
            species_key=p.get("species_key", ""),
            cultivar_key=p.get("cultivar_key"),
            plant_name=p.get("plant_name"),
            planted_on=p.get("planted_on", "1970-01-01"),
            removed_on=p.get("removed_on"),
            current_phase=p.get("current_phase", ""),
            species=labels.species(p.get("species_key", "")),
            cultivar=labels.cultivar(p.get("cultivar_key")),
            detached_at=p.get("_edge_detached_at"),
            detach_reason=p.get("_edge_detach_reason"),
        )
        for p in plants
    ]


@router.post("/{key}/plants/{plant_key}/detach", response_model=DetachPlantResponse, responses=CONFLICT_RESPONSE)
def detach_plant(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance to detach.")],
    body: DetachPlantRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Detach a plant instance from a planting run."""
    result = service.detach_plant(key, plant_key, body.reason, tenant_key=ctx.tenant_key)
    return DetachPlantResponse(**result)


@router.post("/{key}/nutrient-plan", response_model=NutrientPlanAssignResponse, status_code=201)
def assign_nutrient_plan(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    body: NutrientPlanAssignRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Assign a nutrient plan to a planting run."""
    result = service.assign_nutrient_plan(key, body.plan_key, body.assigned_by, tenant_key=ctx.tenant_key)
    return NutrientPlanAssignResponse(**result)


@router.get("/{key}/nutrient-plan")
def get_nutrient_plan(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Return the nutrient plan assigned to a planting run."""
    plan = service.get_nutrient_plan(key, tenant_key=ctx.tenant_key)
    if plan is None:
        return {"plan": None}
    return {"plan": plan}


@router.delete("/{key}/nutrient-plan", status_code=204)
def remove_nutrient_plan(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANTING_RUN, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Remove the nutrient plan assigned to a planting run."""
    service.remove_nutrient_plan(key, tenant_key=ctx.tenant_key)


_CURRENT_WEEK_DESCRIPTION = (
    "1-based week of the nutrient plan, counted through all its phases. Omitted, the server derives it from the "
    "start of the phase most plants of the run are in."
)


@router.get("/{key}/current-dosages", response_model=CurrentDosagesResponse | NoCurrentDosagesResponse)
def get_current_dosages(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    current_week: Annotated[int | None, Query(ge=1, description=_CURRENT_WEEK_DESCRIPTION)] = None,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    plan_service: NutrientPlanService = Depends(get_nutrient_plan_service),
) -> dict[str, Any]:
    """Return the phase entry and dosages that apply to a planting run, also when the entry has no channel."""
    run = service.get_run(key, tenant_key=ctx.tenant_key)
    return plan_service.get_plan_dosages(
        service._repo.get_run_nutrient_plan_key(key),
        service.get_plan_position(run, tenant_key=ctx.tenant_key),
        tenant_key=ctx.tenant_key,
        current_week=current_week,
    )


@router.get("/{key}/active-channels", response_model=list[ActiveChannelResponse])
def get_active_channels(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    current_week: Annotated[int | None, Query(ge=1, description=_CURRENT_WEEK_DESCRIPTION)] = None,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    plan_service: NutrientPlanService = Depends(get_nutrient_plan_service),
):
    """List the active nutrient channels for a planting run today, or in the given plan week."""
    run = service.get_run(key, tenant_key=ctx.tenant_key)
    plan_key = service._repo.get_run_nutrient_plan_key(key)
    if plan_key is None:
        return []
    position = service.get_plan_position(run, tenant_key=ctx.tenant_key)
    if position is None:
        return []
    return plan_service.get_active_channels_for_plan(
        plan_key, position, tenant_key=ctx.tenant_key, current_week=current_week
    )


@router.get("/{key}/watering-schedule", response_model=WateringScheduleCalendarResponse)
def get_watering_schedule(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    days_ahead: int = Query(14, ge=1, le=90, description="Number of days ahead to project the schedule."),
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
):
    """Return the projected watering schedule for a planting run.

    The service verifies the run against ``tenant_key`` itself and forwards the
    tenant to the "last watered" probe (#927), so the redundant pre-check that
    used to stand here is gone.
    """
    result = service.get_watering_schedule(key, days_ahead, tenant_key=ctx.tenant_key)
    return WateringScheduleCalendarResponse(**result)


# ── Plant diary endpoints ────────────────────────────────────────────


def _diary_response(
    entry: PlantDiaryEntry,
    diary_service: PlantDiaryService,
    ctx: TenantContext,
) -> DiaryEntryResponse:
    """Project a diary entry for the caller of this request.

    Thin on purpose: the projection *and* the §7.2 verdict live in
    :func:`diary_entry_response_for_caller`, shared with the standalone
    plant-instance router. An entry read through ``/planting-runs/…`` and the
    same entry read through ``/plant-instances/…`` must answer identically —
    including the corrected analysis state and the ``can_request_analysis``
    flag.
    """
    return diary_entry_response_for_caller(entry, diary_service=diary_service, ctx=ctx)


def _load_entry_in_scope(
    diary_service: PlantDiaryService,
    entry_key: str,
    plant_key: str,
    *,
    tenant_key: str,
) -> PlantDiaryEntry:
    """Load a diary entry, refusing anything outside this tenant *and* this plant.

    The run-scoped diary endpoints used to verify only the **run** against the
    caller's tenant and then load the entry by bare key
    (``diary_service.get_entry(entry_key)``). The entry key was never checked, so
    any member of any tenant could read, update and delete a foreign tenant's
    diary entry by pairing a run of their own with a key they guessed or learnt —
    the run in the URL had nothing to do with the document that was returned.

    Both halves are now checked here. The tenant half is
    :meth:`PlantDiaryService.get_entry_for_tenant`, which answers a foreign entry
    with ``NotFoundError`` and never with a permission error: telling the two
    apart would turn the endpoint into an oracle for the existence of other
    tenants' records (REQ-050 §4.0, AK-12). The plant half is the same answer for
    the same reason, one tenant further in — an entry of *another plant* is not
    addressable through this URL, and saying "forbidden" would confirm the key.
    """
    entry = diary_service.get_entry_for_tenant(entry_key, tenant_key)
    if entry.plant_key != plant_key:
        raise NotFoundError("PlantDiaryEntry", entry_key)
    return entry


@router.get(
    "/{key}/plants/{plant_key}/diary",
    response_model=list[DiaryEntryResponse],
)
def list_plant_diary_entries(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    pagination: PaginationParams = Depends(get_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    plant_service: PlantInstanceService = Depends(get_plant_instance_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """List a plant instance's diary entries within a planting run (paginated).

    **Both** keys in the URL are checked, which they were not (SEC-002). Only
    the run used to be verified against the caller's tenant; ``plant_key`` went
    straight into the query, and the query itself had no tenant predicate — so
    an own run plus a foreign plant returned the other tenant's entries in full.

    The plant is resolved first and answers ``NotFoundError`` (404) for a
    foreign one, never 403 (AK-12): a distinguishable "forbidden" would confirm
    that the plant exists somewhere else in the installation. The listing read
    is tenant-scoped as well — the two guards are not redundant, they close
    different halves: the plant check refuses the *address*, the query filter
    refuses a mis-parented *document* that happens to hang off an own plant.
    """
    service.get_run(key, tenant_key=ctx.tenant_key)
    plant_service.get_plant(plant_key, tenant_key=ctx.tenant_key)
    entries = diary_service.list_entries_for_plant_window(
        plant_key,
        tenant_key=ctx.tenant_key,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return [_diary_response(e, diary_service, ctx) for e in entries]


# tenant-scope-ok: the run is tenant-verified on the line below, and
# PlantDiaryService.create_entry refuses a plant_key that is not a member of
# that run — so the plant inherits the run's ownership rather than being
# resolved from the path.
@router.post(
    "/{key}/plants/{plant_key}/diary",
    response_model=DiaryEntryResponse,
    status_code=201,
)
def create_plant_diary_entry(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    body: DiaryEntryCreateRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.DIARY_ENTRY, Action.CREATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """Create a diary entry for a plant instance within a planting run.

    ``body.photo_refs`` is checked against the attachment catalogue by the
    service before anything is stored (SEC-003) — it is caller-supplied input
    that decides which images REQ-050 §4.4 later hands to an external model.

    The environment snapshot (REQ-013 §2.3a) is captured here exactly as on the
    standalone prefix — the entry hangs off the plant either way, so an entry
    created through a run must not be poorer evidence than the same entry created
    from the plant page.
    """
    service.get_run(key, tenant_key=ctx.tenant_key)
    entry = PlantDiaryEntry(
        tenant_key=ctx.tenant_key,
        created_by=ctx.user_key,
        **body.model_dump(exclude={"capture_environment"}),
    )
    created = diary_service.create_entry(
        plant_key,
        entry,
        run_key=key,
        actor_role=ctx.role,
        capture_environment=body.capture_environment,
    )
    return _diary_response(created, diary_service, ctx)


@router.get(
    "/{key}/plants/{plant_key}/diary/{entry_key}",
    response_model=DiaryEntryResponse,
)
def get_plant_diary_entry(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    entry_key: Annotated[str, Path(description="Document key of the diary entry.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """Return a single plant-diary entry by key."""
    service.get_run(key, tenant_key=ctx.tenant_key)
    entry = _load_entry_in_scope(diary_service, entry_key, plant_key, tenant_key=ctx.tenant_key)
    return _diary_response(entry, diary_service, ctx)


@router.put(
    "/{key}/plants/{plant_key}/diary/{entry_key}",
    response_model=DiaryEntryResponse,
)
def update_plant_diary_entry(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    entry_key: Annotated[str, Path(description="Document key of the diary entry.")],
    body: DiaryEntryUpdateRequest,
    ctx: TenantContext = Depends(require_permission(ResourceType.DIARY_ENTRY, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """Update a plant-diary entry."""
    service.get_run(key, tenant_key=ctx.tenant_key)
    _load_entry_in_scope(diary_service, entry_key, plant_key, tenant_key=ctx.tenant_key)
    data = body.model_dump(exclude_none=True)
    updated = diary_service.update_entry(
        entry_key,
        data,
        tenant_key=ctx.tenant_key,
        user_key=ctx.user_key,
        actor_role=ctx.role,
    )
    return _diary_response(updated, diary_service, ctx)


@router.delete(
    "/{key}/plants/{plant_key}/diary/{entry_key}",
    status_code=204,
)
def delete_plant_diary_entry(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    entry_key: Annotated[str, Path(description="Document key of the diary entry.")],
    ctx: TenantContext = Depends(require_permission(ResourceType.DIARY_ENTRY, Action.DELETE)),
    service: PlantingRunService = Depends(get_planting_run_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """Delete a plant-diary entry."""
    service.get_run(key, tenant_key=ctx.tenant_key)
    _load_entry_in_scope(diary_service, entry_key, plant_key, tenant_key=ctx.tenant_key)
    diary_service.delete_entry(entry_key, tenant_key=ctx.tenant_key)


# ── REQ-050 §2.5.1 — marking an entry for AI analysis ────────────────


@router.post(
    "/{key}/plants/{plant_key}/diary/{entry_key}/request-analysis",
    response_model=DiaryEntryResponse,
)
def request_run_diary_entry_analysis(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    entry_key: Annotated[str, Path(description="Document key of the diary entry.")],
    ctx: TenantContext = Depends(require_permission(ResourceType.DIARY_ENTRY, Action.CREATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """Mark a diary entry for AI analysis — ``none|completed|failed → requested``.

    The whole rule (role, consent, authorship, Light mode) lives in
    :meth:`PlantDiaryService.request_analysis` and is **not** re-implemented
    here: the overview's ``can_request_analysis`` flag is derived from the same
    function, and two copies would disagree at the next change. A viewer gets
    403, a non-author grower gets 403, and an entry an agent already holds gets
    409 ``conflict.invalid_state`` (REQ-050 §6, §7.2, §7.5, AK-01/02/03).
    """
    service.get_run(key, tenant_key=ctx.tenant_key)
    _load_entry_in_scope(diary_service, entry_key, plant_key, tenant_key=ctx.tenant_key)
    updated = diary_service.request_analysis(
        entry_key,
        tenant_key=ctx.tenant_key,
        user_key=ctx.user_key,
        role=ctx.role,
    )
    return _diary_response(updated, diary_service, ctx)


@router.delete(
    "/{key}/plants/{plant_key}/diary/{entry_key}/request-analysis",
    response_model=DiaryEntryResponse,
)
def cancel_run_diary_entry_analysis(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    entry_key: Annotated[str, Path(description="Document key of the diary entry.")],
    ctx: TenantContext = Depends(require_permission(ResourceType.DIARY_ENTRY, Action.UPDATE)),
    service: PlantingRunService = Depends(get_planting_run_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """Withdraw the marking — ``requested → none``, only while unclaimed (AK-03).

    Returns the entry rather than 204: the caller needs to see the state it
    actually ended up in, and an entry an agent claimed between rendering and
    clicking answers 409 instead of silently doing nothing.
    """
    service.get_run(key, tenant_key=ctx.tenant_key)
    _load_entry_in_scope(diary_service, entry_key, plant_key, tenant_key=ctx.tenant_key)
    updated = diary_service.cancel_analysis_request(
        entry_key,
        tenant_key=ctx.tenant_key,
        user_key=ctx.user_key,
        role=ctx.role,
    )
    return _diary_response(updated, diary_service, ctx)


@router.get(
    "/{key}/diary",
    response_model=list[RunDiaryEntryResponse],
)
def list_run_diary_entries(
    key: Annotated[str, Path(description="Document key of the planting run.")],
    pagination: PaginationParams = Depends(get_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantingRunService = Depends(get_planting_run_service),
    diary_service: PlantDiaryService = Depends(get_plant_diary_service),
):
    """List all diary entries across the plants of a planting run (paginated).

    **This used to be a second, hand-written copy of the projection.** The rows
    arrive from the repository as raw dicts (the aggregation carries plant
    labels alongside each entry), and the response was assembled here field by
    field. That is how the two halves of REQ-050 §5 got lost on this path: the
    lease correction was not applied, and a ``can_request_analysis`` added to
    the schema would have been filled with one blanket value for every row of
    the page — or not at all.

    The dict is therefore parsed back into the domain model and handed to the
    same :func:`_diary_response` every other diary endpoint uses. The parse is
    lossless rather than lenient: the repository already validates each document
    through ``PlantDiaryEntry`` and dumps it by alias
    (``plant_diary_repository.get_by_run``), so what arrives here is a
    round-trip of the model, not a raw ArangoDB document.
    """
    service.get_run(key, tenant_key=ctx.tenant_key)
    entries = diary_service.list_entries_for_run_window(
        key,
        tenant_key=ctx.tenant_key,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    results = []
    for item in entries:
        diary_data = item.get("diary_entry") or {}
        if not diary_data:
            # A dangling edge: the entry document is gone while its edge to the
            # plant survived. Such a row is skipped instead of rendered from
            # defaults — a placeholder entry with an empty text and the type
            # "note" is not an entry anyone wrote, and the previous code raised
            # ``AttributeError`` (500) on it anyway.
            continue
        results.append(
            RunDiaryEntryResponse(
                plant_key=item.get("plant_key", ""),
                plant_id=item.get("plant_id", ""),
                plant_name=item.get("plant_name"),
                diary_entry=_diary_response(PlantDiaryEntry(**diary_data), diary_service, ctx),
            )
        )
    return results
