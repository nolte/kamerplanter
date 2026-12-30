from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.mapping import to_response
from app.api.v1.harvest.schemas import (
    HarvestBatchCreate,
    HarvestBatchResponse,
    HarvestBatchUpdate,
    HarvestCompleteRequest,
    HarvestCompleteResponse,
    HarvestIndicatorResponse,
    ObservationCreate,
    ObservationResponse,
    QualityAssessmentCreate,
    QualityAssessmentResponse,
    RunHarvestCompleteResponse,
    YieldMetricCreate,
    YieldMetricResponse,
)
from app.common.auth import get_current_tenant, require_permission
from app.common.dependencies import get_harvest_service
from app.common.openapi_responses import CONFLICT_RESPONSE, NOT_FOUND_RESPONSE
from app.common.pagination import PaginationParams, get_pagination
from app.core.permissions import Action, ResourceType
from app.domain.models.harvest import (
    HarvestBatch,
    HarvestIndicator,
    HarvestObservation,
    QualityAssessment,
    YieldMetric,
)
from app.domain.models.tenant_context import TenantContext
from app.domain.services.harvest_service import HarvestService

router = APIRouter(prefix="/harvest", tags=["harvest"], responses=NOT_FOUND_RESPONSE)


def _indicator_response(i: HarvestIndicator) -> HarvestIndicatorResponse:
    return to_response(i, HarvestIndicatorResponse)


def _observation_response(o: HarvestObservation) -> ObservationResponse:
    return to_response(o, ObservationResponse)


def _batch_response(b: HarvestBatch) -> HarvestBatchResponse:
    return to_response(b, HarvestBatchResponse)


def _quality_response(q: QualityAssessment) -> QualityAssessmentResponse:
    return to_response(q, QualityAssessmentResponse)


def _yield_response(y: YieldMetric) -> YieldMetricResponse:
    return to_response(y, YieldMetricResponse)


@router.get("/indicators", response_model=list[HarvestIndicatorResponse])
def list_indicators(
    pagination: PaginationParams = Depends(get_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """List harvest-readiness indicators (paginated)."""
    indicators = service.list_indicators_window(pagination.offset, pagination.limit)
    return [_indicator_response(i) for i in indicators]


@router.get("/species/{species_key}/indicators", response_model=list[HarvestIndicatorResponse])
def get_indicators_for_species(
    species_key: Annotated[str, Path(description="Document key of the species.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """List the harvest-readiness indicators defined for a species."""
    indicators = service.get_indicators_for_species(species_key)
    return [_indicator_response(i) for i in indicators]


@router.post("/plants/{plant_key}/observations", response_model=ObservationResponse, status_code=201)
def create_observation(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    body: ObservationCreate,
    ctx: TenantContext = Depends(require_permission(ResourceType.HARVEST, Action.CREATE)),
    service: HarvestService = Depends(get_harvest_service),
):
    """Record a harvest-readiness observation for a plant.

    A ``plant_key`` outside the caller's tenant answers **404** — the write-side
    twin of the read #927 closed (#948).
    """
    observation = HarvestObservation(**body.model_dump())
    created = service.record_observation(plant_key, observation, tenant_key=ctx.tenant_key)
    return _observation_response(created)


@router.get("/plants/{plant_key}/observations", response_model=list[ObservationResponse])
def list_observations(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    pagination: PaginationParams = Depends(get_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """List a plant's harvest-readiness observations (paginated).

    A ``plant_key`` belonging to another tenant yields an empty list — the
    tenant scope is enforced in the repository query (#927).
    """
    observations = service.get_observations_window(
        plant_key,
        pagination.offset,
        pagination.limit,
        tenant_key=ctx.tenant_key,
    )
    return [_observation_response(o) for o in observations]


@router.get("/plants/{plant_key}/readiness")
def assess_readiness(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """Assess a plant's current harvest readiness.

    A ``plant_key`` belonging to another tenant assesses nothing (#927).
    """
    return service.assess_readiness(plant_key, tenant_key=ctx.tenant_key)


@router.get("/batches", response_model=list[HarvestBatchResponse])
def list_batches(
    pagination: PaginationParams = Depends(get_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """List the tenant's harvest batches (paginated)."""
    batches = service.list_batches_window(pagination.offset, pagination.limit, tenant_key=ctx.tenant_key)
    return [_batch_response(b) for b in batches]


# tenant-scope-ok: HarvestService.create_harvest_batch runs the Karenz gate
# through IpmService.check_harvest_safety(..., tenant_key=batch.tenant_key),
# which refuses a foreign plant with 404 before anything is persisted (#1619).
@router.post("/plants/{plant_key}/batches", response_model=HarvestBatchResponse, status_code=201)
def create_batch(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    body: HarvestBatchCreate,
    ctx: TenantContext = Depends(require_permission(ResourceType.HARVEST, Action.CREATE)),
    service: HarvestService = Depends(get_harvest_service),
):
    """Create a harvest batch for a plant.

    ``harvested_by_key`` is the caller's account, taken from the resolved
    context and never from the body (#1669): ``HarvestBatchCreate`` does not
    declare the field, so a body carrying it is ignored by the schema and the
    stored value is always this one.
    """
    batch = HarvestBatch(**body.model_dump(), tenant_key=ctx.tenant_key, harvested_by_key=ctx.user_key)
    created = service.create_harvest_batch(plant_key, batch, tenant_key=ctx.tenant_key)
    return _batch_response(created)


@router.post("/plants/{plant_key}/complete", response_model=HarvestCompleteResponse, responses=CONFLICT_RESPONSE)
def complete_harvest(
    plant_key: Annotated[str, Path(description="Document key of the plant instance.")],
    body: HarvestCompleteRequest | None = None,
    ctx: TenantContext = Depends(require_permission(ResourceType.HARVEST, Action.UPDATE)),
    service: HarvestService = Depends(get_harvest_service),
):
    """REQ-007 — explicit 'Ernte abschließen': end the plant's lifecycle as harvested."""
    on_date = body.on_date if body else None
    plant = service.complete_harvest(plant_key, tenant_key=ctx.tenant_key, on_date=on_date)
    return HarvestCompleteResponse(
        plant_key=plant.key or plant_key,
        termination_type=plant.termination_type.value if plant.termination_type else None,
        removed_on=plant.removed_on,
    )


@router.post("/runs/{run_key}/complete", response_model=RunHarvestCompleteResponse, responses=CONFLICT_RESPONSE)
def complete_run_harvest(
    run_key: Annotated[str, Path(description="Document key of the planting run.")],
    body: HarvestCompleteRequest | None = None,
    ctx: TenantContext = Depends(require_permission(ResourceType.HARVEST, Action.UPDATE)),
    service: HarvestService = Depends(get_harvest_service),
):
    """REQ-007 — explicit 'Ernte abschließen' for a whole run: terminate all active instances."""
    on_date = body.on_date if body else None
    result = service.complete_harvest_for_run(run_key, tenant_key=ctx.tenant_key, on_date=on_date)
    return RunHarvestCompleteResponse(**result)


@router.get("/batches/{key}", response_model=HarvestBatchResponse)
def get_batch(
    key: Annotated[str, Path(description="Document key of the harvest batch.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """Return a single harvest batch by key."""
    return _batch_response(service.get_batch(key, tenant_key=ctx.tenant_key))


@router.put("/batches/{key}", response_model=HarvestBatchResponse)
def update_batch(
    key: Annotated[str, Path(description="Document key of the harvest batch.")],
    body: HarvestBatchUpdate,
    ctx: TenantContext = Depends(require_permission(ResourceType.HARVEST, Action.UPDATE)),
    service: HarvestService = Depends(get_harvest_service),
):
    """Update a harvest batch."""
    data = body.model_dump(exclude_none=True)
    updated = service.update_batch(key, data, tenant_key=ctx.tenant_key)
    return _batch_response(updated)


@router.post("/batches/{batch_key}/quality", response_model=QualityAssessmentResponse, status_code=201)
def create_quality_assessment(
    batch_key: Annotated[str, Path(description="Document key of the harvest batch.")],
    body: QualityAssessmentCreate,
    ctx: TenantContext = Depends(require_permission(ResourceType.HARVEST, Action.CREATE)),
    service: HarvestService = Depends(get_harvest_service),
):
    """Record a quality assessment for a harvest batch.

    ``assessed_by_key`` is the caller's account, taken from the resolved context
    and never from the body (#1663): ``QualityAssessmentCreate`` does not
    declare the field, so a body carrying it is ignored by the schema and the
    stored value is always this one.
    """
    assessment = QualityAssessment(**body.model_dump(), assessed_by_key=ctx.user_key)
    created = service.create_quality_assessment(batch_key, assessment, tenant_key=ctx.tenant_key)
    return _quality_response(created)


@router.get("/batches/{batch_key}/quality", response_model=QualityAssessmentResponse | None)
def get_quality(
    batch_key: Annotated[str, Path(description="Document key of the harvest batch.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """Return the quality assessment of a harvest batch, if any."""
    service.get_batch(batch_key, tenant_key=ctx.tenant_key)
    q = service.get_quality(batch_key)
    return _quality_response(q) if q else None


@router.post("/batches/{batch_key}/yield", response_model=YieldMetricResponse, status_code=201)
def create_yield_metric(
    batch_key: Annotated[str, Path(description="Document key of the harvest batch.")],
    body: YieldMetricCreate,
    ctx: TenantContext = Depends(require_permission(ResourceType.HARVEST, Action.CREATE)),
    service: HarvestService = Depends(get_harvest_service),
):
    """Record a yield metric for a harvest batch."""
    metric = YieldMetric(**body.model_dump())
    created = service.create_yield_metric(batch_key, metric, tenant_key=ctx.tenant_key)
    return _yield_response(created)


@router.get("/batches/{batch_key}/yield", response_model=YieldMetricResponse | None)
def get_yield(
    batch_key: Annotated[str, Path(description="Document key of the harvest batch.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """Return the yield metric of a harvest batch, if any."""
    service.get_batch(batch_key, tenant_key=ctx.tenant_key)
    y = service.get_yield(batch_key)
    return _yield_response(y) if y else None


@router.get("/species/{species_key}/yield-stats")
def get_yield_stats(
    species_key: Annotated[str, Path(description="Document key of the species.")],
    days_back: int = Query(365, ge=1, description="Look-back window in days for the statistics."),
    ctx: TenantContext = Depends(get_current_tenant),
    service: HarvestService = Depends(get_harvest_service),
):
    """Return aggregated yield statistics for a species."""
    return service.get_yield_stats(species_key, days_back, tenant_key=ctx.tenant_key)
