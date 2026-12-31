from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.care_reminders.schemas import CareDashboardEntryResponse
from app.common.auth import get_current_tenant
from app.common.dependencies import get_care_reminder_service
from app.common.enums import ReminderType
from app.common.locale import get_request_locale
from app.domain.models.care_reminder import CareDashboardEntry
from app.domain.models.tenant_context import TenantContext
from app.domain.services.care_reminder_service import CareReminderService

router = APIRouter(prefix="/care-reminders", tags=["care-reminders"])

#: The generated size (``THUMBNAIL_SIZES``) that fits a list row.
_PHOTO_PX = 128


def _entry_to_response(entry: CareDashboardEntry, tenant_slug: str) -> CareDashboardEntryResponse:
    photo_uri = (
        f"/api/v1/t/{tenant_slug}/attachments/{entry.photo_ref}/thumbnails/{_PHOTO_PX}" if entry.photo_ref else None
    )
    return CareDashboardEntryResponse(**entry.model_dump(exclude={"photo_ref"}), photo_uri=photo_uri)


@router.get("/dashboard", response_model=list[CareDashboardEntryResponse])
def get_care_dashboard(
    ctx: TenantContext = Depends(get_current_tenant),
    service: CareReminderService = Depends(get_care_reminder_service),
    language: str = Depends(get_request_locale),
    location_key: Annotated[
        str | None, Query(max_length=254, description="Only plants at this location or below it; 404 if it is gone.")
    ] = None,
    reminder_type: Annotated[
        list[ReminderType] | None, Query(description="Only these care types; repeat for several.")
    ] = None,
    range_days: Annotated[
        int | None, Query(ge=0, le=7, description="List what comes due within that many days (default: two).")
    ] = None,
):
    """Build the care dashboard from the active plants of the current tenant.

    Tenant isolation is enforced via ``get_current_tenant``; only plants of the
    authenticated tenant are considered (removed plants are excluded). Species names
    follow the request's language (``Accept-Language``, #2902).

    The seasonal watering interval follows the hemisphere of each plant's own site
    (REQ-022, #3201); the former ``hemisphere`` query parameter is gone, because one
    value per request cannot serve a tenant with sites on both hemispheres.
    """
    entries = service.get_care_dashboard_for_tenant(
        tenant_key=ctx.tenant_key,
        language=language,
        location_key=location_key,
        reminder_types=reminder_type,
        range_days=range_days,
    )
    return [_entry_to_response(e, ctx.tenant_slug) for e in entries]
