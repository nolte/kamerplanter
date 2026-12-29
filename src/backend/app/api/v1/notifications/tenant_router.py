"""Tenant-scoped notification API endpoints (REQ-030).

All endpoints are mounted under /api/v1/t/{tenant_slug}/notifications/.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.v1.auth.router import limiter
from app.api.v1.notifications.schemas import (
    ChannelStatusResponse,
    NotificationListResponse,
    NotificationPreferencesRequest,
    NotificationPreferencesResponse,
    NotificationResponse,
    PwaSubscribeRequest,
    PwaSubscribeResponse,
    PwaUnsubscribeRequest,
    PwaUnsubscribeResponse,
    TestNotificationRequest,
    TestNotificationResponse,
    UnreadCountResponse,
    VapidPublicKeyResponse,
)
from app.common.auth import get_current_tenant, require_account_principal
from app.common.dependencies import get_care_reminder_service, get_notification_service
from app.common.enums import ReminderType
from app.common.exceptions import ForbiddenError, NotFoundError
from app.common.openapi_responses import NOT_FOUND_RESPONSE
from app.common.pagination import PaginationParams, get_pagination
from app.config.settings import settings
from app.domain.engines.apprise_url_secrets import masked_channels
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.models.notification import CARE_CONFIRM_ACTIONS, CARE_TYPE_PREFIX, NotificationPreferences
from app.domain.models.tenant_context import TenantContext
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.notification_service import NotificationService, require_accepted_action

#: Actionable ``action_id`` values that confirm the source care reminder (§4.2).
_CARE_CONFIRM_ACTIONS: frozenset[str] = CARE_CONFIRM_ACTIONS

#: Notification types whose confirm action reaches the care writes (§4.2).
#:
#: A named constant rather than a literal in the branch, because the frontend holds
#: the same prefix in ``src/frontend/src/utils/careConfirmActions.ts`` and
#: ``tests/api/test_notification_act_role_gate.py`` compares the two. The
#: action-id half of that pair was checked from the day it was written; the prefix
#: half was not, so a rename on either side moved the branch condition apart from
#: the condition the UI shows the button on — a viewer offered a button that can
#: only answer 403, or a grower refused one (SEC-006 of the #1443 review).
_CARE_TYPE_PREFIX = CARE_TYPE_PREFIX

# Writes of the caller's ACCOUNT-WIDE settings below depend on
# ``require_account_principal``: the tenant in the path admits a tenant-scoped API
# key, but these settings span every tenant of its owner (#1851).
router = APIRouter(prefix="/notifications", tags=["notifications"], responses=NOT_FOUND_RESPONSE)


def _notification_response(n) -> NotificationResponse:
    """Convert domain Notification to API response."""
    return NotificationResponse(
        key=n.key or "",
        tenant_key=n.tenant_key,
        user_key=n.user_key,
        notification_type=n.notification_type,
        title=n.title,
        body=n.body,
        urgency=n.urgency,
        data=n.data,
        actions=[{"action_id": a.action_id, "title": a.title, "uri": a.uri} for a in n.actions],
        image_url=n.image_url,
        group_key=n.group_key,
        channels_sent=n.channels_sent,
        channels_failed=n.channels_failed,
        status=n.status,
        read_at=n.read_at,
        acted_at=n.acted_at,
        acted_action_id=n.acted_action_id,
        escalation_level=n.escalation_level,
        parent_notification_key=n.parent_notification_key,
        created_at=n.created_at,
        updated_at=n.updated_at,
    )


# ── List notifications ───────────────────────────────────────────────


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    pagination: PaginationParams = Depends(get_pagination),
    unread_only: bool = Query(False, description="If true, return only unread notifications."),
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationListResponse:
    """List notifications for the current user within this tenant."""
    items = service.list_notifications(
        user_key=ctx.user_key,
        tenant_key=ctx.tenant_key,
        limit=pagination.limit,
        offset=pagination.offset,
        unread_only=unread_only,
    )
    unread_count = service.count_unread(
        user_key=ctx.user_key,
        tenant_key=ctx.tenant_key,
    )
    return NotificationListResponse(
        items=[_notification_response(n) for n in items],
        total=len(items),
        unread_count=unread_count,
    )


# ── Unread count ─────────────────────────────────────────────────────


@router.get("/count", response_model=UnreadCountResponse)
def count_unread(
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> UnreadCountResponse:
    """Count unread notifications for the current user."""
    count = service.count_unread(
        user_key=ctx.user_key,
        tenant_key=ctx.tenant_key,
    )
    return UnreadCountResponse(unread_count=count)


# ── Mark as read ─────────────────────────────────────────────────────


@router.post(
    "/{notification_key}/read",
    response_model=NotificationResponse,
)
def mark_read(
    notification_key: Annotated[str, Path(description="Document key of the notification.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationResponse:
    """Mark a notification as read."""
    result = service.mark_read(notification_key, ctx.tenant_key, user_key=ctx.user_key)
    if result is None:
        raise NotFoundError(
            entity="Notification",
            key=notification_key,
        )
    return _notification_response(result)


# ── Mark as acted ────────────────────────────────────────────────────


@router.post(
    "/{notification_key}/act",
    response_model=NotificationResponse,
)
def mark_acted(
    notification_key: Annotated[str, Path(description="Document key of the notification.")],
    action_id: str = Query(..., min_length=1, description="Identifier of the actionable button that was tapped."),
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
    care_service: CareReminderService = Depends(get_care_reminder_service),
) -> NotificationResponse:
    """Perform an actionable-button callback (REQ-030 §4.2, Issue #742).

    A one-tap ``Done`` on an actionable care notification both confirms the source
    reminder (creating a ``CareConfirmation`` and closing the pending care task) and
    marks the notification acted+read — in a single step. Ownership is verified
    fail-closed first; a foreign/missing notification yields 404 without disclosing
    which. Non-care notifications simply stamp acted+read.

    **Which actions** (#3397): one the notification offers, `dismiss` (closes it without doing anything), or on a
    care notification any confirming id (`confirm`, `confirm_watering`, `done`). Anything else is a 422 and stamps
    nothing. The action taken is returned as `acted_action_id`.

    **Acting twice** records the care once: confirming a notification that is already confirmed, or whose task was
    completed elsewhere, answers 200 without a second confirmation. A later `dismiss` does not replace a stored
    action. Confirming a watering can put the plant's **next** reminder on the same notification; it is then
    returned as that new, unread one.

    **The confirming branch is rank-gated, the rest of the route is not** (#1441).
    Stamping read/acted is per-user state that belongs to the addressee whatever
    their rank, so gating the whole route would take a viewer's own inbox away from
    them. But the confirmation this branch performs persists a ``CareConfirmation``
    and a ``WateringLog`` — precisely the write ``require_permission('watering-log',
    CREATE)`` refuses a viewer on the direct route — so the branch carries the same
    rank condition, resolved through the same authority
    (:meth:`MembershipEngine.can_edit_resource`) rather than a second role list that
    could drift from it. An under-privileged caller is refused explicitly with 403
    and nothing is stamped: silently skipping the confirmation while dropping the
    reminder out of the unread badge would leave the plant unwatered and say so
    nowhere.

    **A `care.*` notification without a usable `plant_key` is unacknowledgeable for
    a viewer, and that is deliberate** (SEC-007 of the #1443 review). The rank check
    runs *before* `plant_key` and `reminder_type` are read, so such a row answers 403
    for an under-privileged addressee even though the branch would then have
    confirmed nothing at all. Ordering it the other way — resolve first, refuse only
    when a confirmation would really happen — would make the response depend on the
    *contents* of the row: a 200 would tell the caller the notification carries no
    plant, and the gate would be as good as its weakest payload. Fail-closed on the
    rank alone is the cheaper contract, and the cost is one stuck row in an inbox,
    which `mark_read` still clears.
    """
    notif = service.get_notification(notification_key, ctx.tenant_key, user_key=ctx.user_key)
    if notif is None:
        raise NotFoundError(entity="Notification", key=notification_key)

    require_accepted_action(notif, action_id)

    # §4.2 — confirm the source care reminder for an actionable care notification.
    if notif.notification_type.startswith(_CARE_TYPE_PREFIX) and action_id in _CARE_CONFIRM_ACTIONS:
        if not MembershipEngine.can_edit_resource(ctx.role):
            raise ForbiddenError(f"Your role '{ctx.role.value}' may not confirm a care reminder in this tenant.")
        if notif.acted_at is not None and notif.acted_action_id in _CARE_CONFIRM_ACTIONS:
            return _notification_response(notif)
        plant_key = notif.data.get("plant_key")
        raw_reminder_type = notif.data.get("reminder_type")
        if plant_key and raw_reminder_type:
            try:
                reminder_type = ReminderType(raw_reminder_type)
            except ValueError:
                reminder_type = None
            if reminder_type is not None:
                care_service.confirm_announced_reminder(
                    plant_key,
                    reminder_type,
                    announced_task_key=notif.data.get("task_key"),
                    tenant_key=ctx.tenant_key,
                    user_key=ctx.user_key,
                )
                # The confirmation may have scheduled the next watering and announced it on this very row (#769).
                # Stamping it now would close a reminder nobody has seen: out of the badge, never escalated.
                current = service.get_notification(notification_key, ctx.tenant_key, user_key=ctx.user_key)
                if current is not None and current.data.get("task_key") != notif.data.get("task_key"):
                    return _notification_response(current)

    # Stamp read + acted so the notification drops out of the unread badge.
    service.mark_read(notification_key, ctx.tenant_key, user_key=ctx.user_key)
    result = service.mark_acted(notification_key, ctx.tenant_key, action_id, user_key=ctx.user_key)
    if result is None:
        raise NotFoundError(entity="Notification", key=notification_key)
    return _notification_response(result)


# ── Preferences ──────────────────────────────────────────────────────


@router.get("/preferences", response_model=NotificationPreferencesResponse)
def get_preferences(
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationPreferencesResponse:
    """Get notification preferences for the current user (Apprise URLs masked, #2113)."""
    prefs = service.get_preferences(ctx.user_key)
    return NotificationPreferencesResponse(
        key=prefs.key,
        user_key=prefs.user_key or ctx.user_key,
        channels=masked_channels(prefs.channels),
        quiet_hours=prefs.quiet_hours,
        batching=prefs.batching,
        escalation=prefs.escalation,
        type_overrides=prefs.type_overrides,
        daily_summary=prefs.daily_summary,
        created_at=prefs.created_at,
        updated_at=prefs.updated_at,
    )


@router.put(
    "/preferences", response_model=NotificationPreferencesResponse, dependencies=[Depends(require_account_principal)]
)
def update_preferences(
    body: NotificationPreferencesRequest,
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationPreferencesResponse:
    """Update notification preferences for the current user.

    A masked Apprise placeholder (``tgram://****#1``) sent back keeps the stored URL
    it stands for; the answer is masked like the GET (#2113).
    """
    prefs = NotificationPreferences(
        user_key=ctx.user_key,
        channels=body.channels,
        quiet_hours=body.quiet_hours,
        batching=body.batching,
        escalation=body.escalation,
        type_overrides=body.type_overrides,
        daily_summary=body.daily_summary,
    )
    updated = service.update_preferences(ctx.user_key, prefs, tenant_key=ctx.tenant_key)
    return NotificationPreferencesResponse(
        key=updated.key,
        user_key=updated.user_key,
        channels=masked_channels(updated.channels),
        quiet_hours=updated.quiet_hours,
        batching=updated.batching,
        escalation=updated.escalation,
        type_overrides=updated.type_overrides,
        daily_summary=updated.daily_summary,
        created_at=updated.created_at,
        updated_at=updated.updated_at,
    )


# ── Channel status ──────────────────────────────────────────────────


@router.get(
    "/channels/status",
    response_model=list[ChannelStatusResponse],
)
async def channel_status(
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> list[ChannelStatusResponse]:
    """Health status of all registered notification channels."""
    statuses = await service.get_channel_status()
    return [
        ChannelStatusResponse(
            channel_key=s["channel_key"],
            healthy=s["healthy"],
            supports_actions=s["supports_actions"],
            supports_batching=s["supports_batching"],
        )
        for s in statuses
    ]


# ── Test notification ───────────────────────────────────────────────


@router.post("/test", response_model=TestNotificationResponse)
@limiter.limit(settings.rate_limit_notification_test)
async def send_test_notification(
    request: Request,
    body: TestNotificationRequest,
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> TestNotificationResponse:
    """Send a test notification through the caller's own configured channel.

    Rate limited per client address (``settings.rate_limit_notification_test``).
    The previous version of this docstring promised "5 requests per hour per
    user" and no limiter existed in this module at all — an unbacked claim found
    by the #1353 write-route sweep, and the reason the route is allowlisted there
    rather than gated: the notification goes to the caller's own channel with a
    fixed body, so a domain role is the wrong axis, but the volume still needs a
    bound.

    ``request`` is unused by the body and required by the decorator: slowapi
    inspects the signature and raises ``No "request" or "websocket" argument`` at
    decoration time, so deleting it as dead breaks the import rather than quietly
    disarming the limit.
    """
    result = await service.send_test(
        user_key=ctx.user_key,
        tenant_key=ctx.tenant_key,
        channel_key=body.channel_key,
    )
    return TestNotificationResponse(
        status=result.get("status", "error"),
        channel_key=body.channel_key,
        success=result.get("success", False),
        error=result.get("error"),
    )


# ── Web Push (PWA) ───────────────────────────────────────────────────


@router.get("/pwa/vapid-public-key", response_model=VapidPublicKeyResponse)
def get_vapid_public_key(
    ctx: TenantContext = Depends(get_current_tenant),
) -> VapidPublicKeyResponse:
    """Return the VAPID public key for client-side Web Push subscription."""
    return VapidPublicKeyResponse(vapid_public_key=settings.vapid_public_key)


@router.post("/pwa/subscribe", response_model=PwaSubscribeResponse, dependencies=[Depends(require_account_principal)])
def subscribe_pwa(
    body: PwaSubscribeRequest,
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> PwaSubscribeResponse:
    """Register a Web Push subscription for the current user."""
    endpoint = service.subscribe_pwa(
        user_key=ctx.user_key,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth=body.auth,
        user_agent=body.user_agent,
    )
    return PwaSubscribeResponse(endpoint=endpoint)


@router.post(
    "/pwa/unsubscribe", response_model=PwaUnsubscribeResponse, dependencies=[Depends(require_account_principal)]
)
def unsubscribe_pwa(
    body: PwaUnsubscribeRequest,
    ctx: TenantContext = Depends(get_current_tenant),
    service: NotificationService = Depends(get_notification_service),
) -> PwaUnsubscribeResponse:
    """Remove a Web Push subscription for the current user."""
    removed = service.unsubscribe_pwa(user_key=ctx.user_key, endpoint=body.endpoint)
    return PwaUnsubscribeResponse(removed=removed)
