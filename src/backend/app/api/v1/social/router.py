"""REQ-055 §23.5 (F-46) — the accounts a garden has linked at other services.

Linking one begins with a sign-in at the service and comes with the first service (F-47).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status

from app.api.v1.social.schemas import (
    SocialConnectionResponse,
    SocialDisconnect,
    SocialProviderResponse,
    SocialProvidersResponse,
    connection_to_response,
)
from app.common.auth import (
    get_authenticated_with_api_key,
    get_current_tenant,
    get_current_user,
    refuse_in_light_mode,
    require_permission,
)
from app.common.dependencies import get_social_connection_service
from app.common.openapi_responses import (
    CONFLICT_RESPONSE,
    FORBIDDEN_RESPONSE,
    NOT_FOUND_RESPONSE,
    STEP_UP_RESPONSES,
    VALIDATION_RESPONSE,
)
from app.common.pagination import PaginationParams, get_pagination
from app.common.request_ip import resolve_client_ip
from app.config.settings import settings
from app.core.permissions import Action, ResourceType
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.social_connection_service import SocialConnectionService


def _require_linked_accounts() -> None:
    """While they are off, every route but the one that says so answers as if it were not there (REQ-055 §27)."""
    if not settings.social_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND)


router = APIRouter(prefix="/social", tags=["social"])
_linked = APIRouter(
    dependencies=[Depends(_require_linked_accounts)], responses={**NOT_FOUND_RESPONSE, **VALIDATION_RESPONSE}
)

ConnectionKey = Annotated[str, Path(description="Key of the linked account.")]


@router.get(
    "/providers", response_model=SocialProvidersResponse, summary="List the services an account can be linked at"
)
def list_social_providers(
    ctx: TenantContext = Depends(get_current_tenant),
    service: SocialConnectionService = Depends(get_social_connection_service),
) -> SocialProvidersResponse:
    """Also answers while linked accounts are off: `enabled` is false then, and the list is empty."""
    return SocialProvidersResponse(
        enabled=settings.social_enabled,
        providers=[
            SocialProviderResponse(provider_key=provider.provider_key, display_name=provider.display_name)
            for provider in service.providers
        ],
    )


@_linked.get(
    "/connections", response_model=list[SocialConnectionResponse], summary="List the linked accounts of the garden"
)
def list_social_connections(
    pagination: PaginationParams = Depends(get_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: SocialConnectionService = Depends(get_social_connection_service),
) -> list[SocialConnectionResponse]:
    """For every member, the newest first. A disconnected account stays in the list for 30 days."""
    found = service.list_window(tenant_key=ctx.tenant_key, offset=pagination.offset, limit=pagination.limit)
    return [connection_to_response(connection) for connection in found]


@_linked.get("/connections/{key}", response_model=SocialConnectionResponse, summary="Read a linked account")
def get_social_connection(
    key: ConnectionKey,
    ctx: TenantContext = Depends(get_current_tenant),
    service: SocialConnectionService = Depends(get_social_connection_service),
) -> SocialConnectionResponse:
    """For every member. 404 `connection.not_found` also for an account of another garden."""
    return connection_to_response(service.get(key, tenant_key=ctx.tenant_key))


@_linked.post(
    "/connections/{key}/pause",
    response_model=SocialConnectionResponse,
    summary="Pause a linked account",
    dependencies=[Depends(refuse_in_light_mode)],
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE},
)
def pause_social_connection(
    key: ConnectionKey,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: SocialConnectionService = Depends(get_social_connection_service),
) -> SocialConnectionResponse:
    """Growers and leads; the account of the whole garden only leads. Repeating it changes nothing.

    409 `connection.revoked` once it was disconnected, 422 `connection.invalid_transition` when it is not active.
    """
    return connection_to_response(service.pause(key, tenant_key=ctx.tenant_key, actor=user))


@_linked.post(
    "/connections/{key}/resume",
    response_model=SocialConnectionResponse,
    summary="Continue a paused linked account",
    dependencies=[Depends(refuse_in_light_mode)],
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE},
)
def resume_social_connection(
    key: ConnectionKey,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: SocialConnectionService = Depends(get_social_connection_service),
) -> SocialConnectionResponse:
    """Ends a pause somebody of the garden began, with the same roles; any other pause is 422."""
    return connection_to_response(service.resume(key, tenant_key=ctx.tenant_key, actor=user))


@_linked.post(
    "/{provider}/disconnect",
    response_model=SocialConnectionResponse,
    summary="Disconnect a linked account",
    dependencies=[Depends(refuse_in_light_mode)],
    responses={
        **CONFLICT_RESPONSE,
        **STEP_UP_RESPONSES,
        status.HTTP_204_NO_CONTENT: {"description": "Disconnected; the stored entry is damaged and cannot be shown."},
    },
)
def disconnect_social_connection(
    provider: Annotated[str, Path(description="Key of the service the account is at.")],
    body: SocialDisconnect,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: SocialConnectionService = Depends(get_social_connection_service),
) -> SocialConnectionResponse | Response:
    """Whoever linked it, and every lead; the account of the whole garden only leads, with a step-up.

    The stored permission is destroyed at once, whatever the service answers. `status_reason` is
    `remote_revoke_failed` when the service did not confirm that it withdrew the permission too.
    """
    connection = service.disconnect(
        provider,
        body.connection_key,
        tenant_key=ctx.tenant_key,
        actor=user,
        current_password=body.current_password,
        step_up_code=body.step_up_code,
        step_up_token=body.step_up_token,
        authenticated_with_api_key=via_api_key,
        client_ip=client_ip,
    )
    return (
        Response(status_code=status.HTTP_204_NO_CONTENT) if connection is None else connection_to_response(connection)
    )


router.include_router(_linked)
