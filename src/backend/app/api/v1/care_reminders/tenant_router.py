from fastapi import APIRouter, Depends

from app.api.v1.care_reminders.schemas import CareDashboardEntryResponse
from app.common.auth import get_current_tenant
from app.common.dependencies import get_care_reminder_service
from app.common.locale import get_request_locale
from app.domain.models.tenant_context import TenantContext
from app.domain.services.care_reminder_service import CareReminderService

router = APIRouter(prefix="/care-reminders", tags=["care-reminders"])


@router.get("/dashboard", response_model=list[CareDashboardEntryResponse])
def get_care_dashboard(
    ctx: TenantContext = Depends(get_current_tenant),
    service: CareReminderService = Depends(get_care_reminder_service),
    language: str = Depends(get_request_locale),
):
    """Build the care dashboard from the active plants of the current tenant.

    Tenant isolation is enforced via ``get_current_tenant``; only plants of the
    authenticated tenant are considered (removed plants are excluded). Species names
    follow the request's language (``Accept-Language``, #2902).

    The seasonal watering interval follows the hemisphere of each plant's own site
    (REQ-022, #3201); the former ``hemisphere`` query parameter is gone, because one
    value per request cannot serve a tenant with sites on both hemispheres.
    """
    entries = service.get_care_dashboard_for_tenant(tenant_key=ctx.tenant_key, language=language)
    return [CareDashboardEntryResponse(**e.model_dump()) for e in entries]
