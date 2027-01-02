"""REQ-055 §23.1 (F-39) — the profile a garden gives one of its plants. Every route is for members of the garden."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request, Response, status

from app.api.v1.auth.router import limiter, user_rate_limit_key
from app.api.v1.plant_identities.schemas import (
    IDENTITY_CHANGES,
    BeforeAfterResponse,
    EventPolicyReset,
    EventPolicyResponse,
    EventPolicyUpdate,
    EventPreviewResponse,
    IdentityCreate,
    IdentityDelete,
    IdentityNudgeResponse,
    IdentityPreviewResponse,
    IdentityResponse,
    IdentitySlugChange,
    IdentityStartResponse,
    IdentityStatusChange,
    IdentityUpdate,
    IdentityViewsResponse,
    IdentityVisibilityChange,
    ShareLinkResponse,
    SlugSuggestionsResponse,
    YearReviewResponse,
    before_after_to_response,
    confirmed_findings,
    event_preview_to_response,
    identity_to_response,
    policy_to_response,
    preview_to_response,
    start_to_response,
    views_to_response,
    year_review_to_response,
)
from app.api.v1.plant_identities.slug_budget import slug_lookup_budget
from app.common.auth import (
    get_authenticated_with_api_key,
    get_current_tenant,
    get_current_user,
    require_account_principal,
    require_permission,
)
from app.common.dependencies import (
    get_plant_event_backfill_service,
    get_plant_identity_service,
    get_plant_profile_event_service,
    get_plant_profile_nudge_service,
)
from app.common.enums import IdentityStatus, IdentityVisibility
from app.common.exceptions import TimelineBackfillUnavailableError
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
from app.domain.engines.plant_identity_engine import PlantIdentityEngine
from app.domain.models.event_policy import DEFAULT_POLICY
from app.domain.models.plant_identity import DisplayName
from app.domain.models.public_projection import PUBLIC_EVENT_CURSOR_PATTERN
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.plant_event_backfill_service import PlantEventBackfillService
from app.domain.services.plant_identity_service import PlantIdentityService
from app.domain.services.plant_profile_event_service import PlantProfileEventService
from app.domain.services.plant_profile_nudge_service import PlantProfileNudgeService

router = APIRouter(tags=["plant-identity"], responses={**NOT_FOUND_RESPONSE, **VALIDATION_RESPONSE})

PlantKey = Annotated[str, Path(description="Document key of the plant instance.")]

_ONE = "/plant-instances/{key}/identity"
_WRITE_RESPONSES = {**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE}
_CHANGES = IDENTITY_CHANGES


@router.get("/identities", response_model=list[IdentityResponse], summary="List the plant profiles of the garden")
def list_identities(
    status_filter: Annotated[
        IdentityStatus | None, Query(alias="status", description="Only profiles with this status.")
    ] = None,
    visibility: Annotated[
        IdentityVisibility | None, Query(description="Only profiles for which this level was chosen.")
    ] = None,
    pagination: PaginationParams = Depends(get_pagination),
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> list[IdentityResponse]:
    """By name. Deleted profiles are never listed."""
    views = service.list_window(
        tenant_key=ctx.tenant_key,
        status=status_filter,
        visibility=visibility,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return [identity_to_response(view) for view in views]


@router.get(
    "/identities/slug-suggestions",
    response_model=SlugSuggestionsResponse,
    summary="Propose addresses for a plant profile",
    responses=FORBIDDEN_RESPONSE,
)
@limiter.limit(settings.rate_limit_identity_slug_suggestions, key_func=user_rate_limit_key)
def suggest_identity_slugs(
    request: Request,
    response: Response,
    display_name: Annotated[str, Query(min_length=1, max_length=60, description="The name the profile will have.")],
    species_key: Annotated[
        str | None, Query(max_length=254, description="Species of the plant; its common name goes into the address.")
    ] = None,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.CREATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> SlugSuggestionsResponse:
    """Three free addresses, 60 requests an hour for each person."""
    return SlugSuggestionsResponse(
        suggestions=service.suggest_slugs(display_name, species_key, tenant_key=ctx.tenant_key, language=user.locale)
    )


@router.get(_ONE, response_model=IdentityResponse, summary="Read the profile of a plant")
def get_identity(
    key: PlantKey,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> IdentityResponse:
    """404 `identity.not_found` when the plant has none."""
    return identity_to_response(service.get(key, tenant_key=ctx.tenant_key))


@router.get(
    f"{_ONE}/preview", response_model=IdentityPreviewResponse, summary="Preview the public page of a plant profile"
)
def preview_identity(
    key: PlantKey,
    visibility: Annotated[
        IdentityVisibility, Query(description="The level to preview; the profile need not have it.")
    ] = IdentityVisibility.UNLISTED,
    display_name: Annotated[
        DisplayName | None,
        Query(description="Preview a new profile with this name instead, as `POST` would make it. Nothing is stored."),
    ] = None,
    ctx: TenantContext = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> IdentityPreviewResponse:
    """What people outside the garden would see, made by the same code as the public page. It changes nothing, and
    like every answer about a garden it is stored by no cache (`Cache-Control: no-store`).

    A profile the operator blocked, one of a cannabis plant and the level `internal` have no public view: `profile`
    is `null` and `hidden_because` says why.

    `withheld_names` are names the garden itself gave the species or cultivar, which hold a hint and were not
    confirmed since: the public page leaves them out. Choosing the level again asks about them.

    `profile.avatar_url` and `profile.header_url` are the addresses for the public: they answer 404 until the profile
    can be seen. The garden shows the same pictures from `member_avatar_url` and `member_header_url`.
    """
    if display_name is None:
        preview = service.preview(key, visibility, tenant_key=ctx.tenant_key)
    else:
        preview = service.preview_unsaved(
            key, visibility, display_name=display_name, tenant_key=ctx.tenant_key, actor=user
        )
    return preview_to_response(preview, ctx.tenant_slug)


@router.get(
    f"{_ONE}/preview/events", response_model=EventPreviewResponse, summary="Preview the events of a public profile"
)
def preview_identity_events(
    key: PlantKey,
    visibility: Annotated[
        IdentityVisibility, Query(description="The level to preview; the profile need not have it.")
    ] = IdentityVisibility.UNLISTED,
    cursor: Annotated[
        str | None,
        Query(pattern=PUBLIC_EVENT_CURSOR_PATTERN, description="`next_cursor` of the previous page; opaque."),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=50, description="Maximum number of events to return (1-50).")] = 20,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantProfileEventService = Depends(get_plant_profile_event_service),
) -> EventPreviewResponse:
    """`items[].event` is field by field what `GET /api/v1/public/plants/{address}/events` shows at this level, in the
    language of the profile. Empty where the preview of the profile names a reason to hide it.

    404 `identity.not_found` when the plant has no profile.
    """
    preview = service.preview(key, visibility, limit=limit, cursor=cursor, tenant_key=ctx.tenant_key)
    return event_preview_to_response(preview, visibility, ctx.tenant_slug)


@router.get(
    f"{_ONE}/views",
    response_model=IdentityViewsResponse,
    summary="Read how often a plant profile was looked at",
    responses=FORBIDDEN_RESPONSE,
)
def get_identity_views(
    key: PlantKey,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> IdentityViewsResponse:
    """For members who may change the profile. It counts looks, not people: the garden's own are among them, previews
    of a link in a messenger are not. Nothing is counted while the profile is paused, blocked or archived.

    404 `identity.not_found` when the plant has no profile.
    """
    return views_to_response(service.views(key, tenant_key=ctx.tenant_key))


@router.get(f"{_ONE}/year-review", response_model=YearReviewResponse, summary="Read a year of a plant in numbers")
def get_identity_year_review(
    key: PlantKey,
    year: Annotated[
        int | None, Query(ge=1900, le=2200, description="Without it the running year, in the garden's time zone.")
    ] = None,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantProfileEventService = Depends(get_plant_profile_event_service),
) -> YearReviewResponse:
    """How often it was watered, how many new leaves and photos came; no day, no place, nobody. `review` is `null` for
    a year without any of it, and while the profile is paused, blocked or archived.

    The public page tells of `public_year` only, and only with `show_year_review`. 404 `identity.not_found` when the
    plant has no profile.
    """
    return year_review_to_response(service.year_review(key, year, tenant_key=ctx.tenant_key))


@router.get(
    f"{_ONE}/before-after", response_model=BeforeAfterResponse, summary="Read the oldest and newest photo on a profile"
)
def get_identity_before_after(
    key: PlantKey,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantProfileEventService = Depends(get_plant_profile_event_service),
) -> BeforeAfterResponse:
    """Of the photos people outside the garden see in the events of the profile, whether or not `show_before_after`
    puts the pair on the public page. `pair` is `null` without two such photos of two days, and while the profile is
    seen by its garden only, paused, blocked or archived.

    404 `identity.not_found` when the plant has no profile.
    """
    return before_after_to_response(service.before_after(key, tenant_key=ctx.tenant_key), ctx.tenant_slug)


@router.get(f"{_ONE}/policy", response_model=EventPolicyResponse, summary="Read what a plant profile tells by itself")
def get_identity_policy(
    key: PlantKey,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> EventPolicyResponse:
    """A profile nobody set rules for has the default ones. 404 `identity.not_found` when the plant has no profile."""
    return policy_to_response(service.get(key, tenant_key=ctx.tenant_key).identity)


@router.put(
    f"{_ONE}/policy",
    response_model=EventPolicyResponse,
    summary="Choose what a plant profile tells by itself",
    responses=_WRITE_RESPONSES,
)
@limiter.shared_limit(settings.rate_limit_identity_changes, scope=_CHANGES, key_func=user_rate_limit_key)
def change_identity_policy(
    request: Request,
    response: Response,
    key: PlantKey,
    body: EventPolicyUpdate,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> EventPolicyResponse:
    """Growers and leads. It holds at once, also for events recorded before, but never for those added after the fact
    and never against a level somebody chose for one event.

    409 `WRITE_CONFLICT` when somebody changed the rules since `base_revision`: nothing is stored; read them again.
    422 `policy.unknown_event_type`; 422 `policy.field_not_disclosable` for a detail that is always or never shown. A
    released text with a hint nobody confirmed stays off the profile: `withheld_texts` of the event names it.
    """
    policy = PlantIdentityEngine.policy_of(
        {name: (rule.mode, rule.disclose) for name, rule in body.rules.items()},
        show_own_actions_immediately=body.show_own_actions_immediately,
    )
    view = service.set_policy(key, policy, base_revision=body.base_revision, tenant_key=ctx.tenant_key, actor=user)
    return policy_to_response(view.identity)


@router.post(
    f"{_ONE}/policy/reset",
    response_model=EventPolicyResponse,
    summary="Return to the default rules of a plant profile",
    responses=_WRITE_RESPONSES,
)
@limiter.shared_limit(settings.rate_limit_identity_changes, scope=_CHANGES, key_func=user_rate_limit_key)
def reset_identity_policy(
    request: Request,
    response: Response,
    key: PlantKey,
    body: EventPolicyReset,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> EventPolicyResponse:
    """Growers and leads. Levels chosen for single events stay. 409 `WRITE_CONFLICT` as when the rules are saved: the
    default rules show own photos at once, which somebody may have switched off meanwhile."""
    view = service.set_policy(
        key, DEFAULT_POLICY, base_revision=body.base_revision, tenant_key=ctx.tenant_key, actor=user
    )
    return policy_to_response(view.identity)


@router.get(
    f"{_ONE}/start", response_model=IdentityStartResponse, summary="Read what a new profile of a plant would start with"
)
@limiter.limit(settings.rate_limit_timeline_backfill_requests, key_func=user_rate_limit_key)
def start_identity(
    request: Request,
    response: Response,
    key: PlantKey,
    ctx: TenantContext = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
    backfill: PlantEventBackfillService = Depends(get_plant_event_backfill_service),
) -> IdentityStartResponse:
    """For the page of a plant without a profile: its name, and what the garden already knows of it.

    Counting reads every record of the plant, hence the limit of 30 requests a minute for each person.
    """
    start = service.start(key, tenant_key=ctx.tenant_key, actor=user)
    try:
        known = backfill.count_known(key, tenant_key=ctx.tenant_key)
    except TimelineBackfillUnavailableError:
        known = None
    return start_to_response(start, known)


@router.get(
    f"{_ONE}/nudge", response_model=IdentityNudgeResponse, summary="Ask whether to point somebody to the profile"
)
def get_identity_nudge(
    key: PlantKey,
    ctx: TenantContext = Depends(get_current_tenant),
    service: PlantProfileNudgeService = Depends(get_plant_profile_nudge_service),
) -> IdentityNudgeResponse:
    """Once for each person and plant, until it is dismissed or the plant has a profile."""
    return IdentityNudgeResponse(is_due=service.is_due(key, tenant_key=ctx.tenant_key, user_key=ctx.user_key))


@router.post(
    f"{_ONE}/nudge/dismiss",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Do not point to the profile of this plant again",
    responses=FORBIDDEN_RESPONSE,
    dependencies=[Depends(require_account_principal)],
)
def dismiss_identity_nudge(
    key: PlantKey,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.CREATE)),
    service: PlantProfileNudgeService = Depends(get_plant_profile_nudge_service),
) -> None:
    """Stored at the caller's account, so it holds on every device. Only who may create a profile is asked.

    In light mode, which has one account, it holds for the installation.
    """
    service.dismiss(key, tenant_key=ctx.tenant_key, user_key=ctx.user_key)


@router.post(
    _ONE,
    response_model=IdentityResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Give a plant a profile",
    responses=_WRITE_RESPONSES,
)
@limiter.shared_limit(settings.rate_limit_identity_changes, scope=_CHANGES, key_func=user_rate_limit_key)
def create_identity(
    request: Request,
    response: Response,
    key: PlantKey,
    body: IdentityCreate,
    background_tasks: BackgroundTasks,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.CREATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
    backfill: PlantEventBackfillService = Depends(get_plant_event_backfill_service),
) -> IdentityResponse:
    """The profile is active and seen by its garden only. It is `suspended` from the start when the operator had
    blocked an earlier, deleted profile of the same plant.

    409 `identity.slug_taken` with three free addresses when somebody has the one asked for, whoever that is. After
    30 of these answers in an hour 429; a profile created without a wished address counts as one. 409
    `identity.already_exists`, 422 `PLANT_IDENTITY_LIMIT_REACHED`, 422 `PLANT_IDENTITY_ADDRESS_LIMIT_REACHED` while
    deleted profiles hold as many addresses, 422 `identity.plant_removed` for a plant that left the garden. 404 also
    for a picture that is no photo of this plant.
    """
    with slug_lookup_budget(request, proposes=body.public_slug is None):
        view = service.create(key, body.sent(), tenant_key=ctx.tenant_key, actor=user)
    # After the response is sent: an unreachable broker costs the profile nothing (PS-EVT-006).
    background_tasks.add_task(backfill.on_timeline_opened, key, tenant_key=ctx.tenant_key)
    return identity_to_response(view)


@router.patch(
    _ONE, response_model=IdentityResponse, summary="Change the fields of a plant profile", responses=_WRITE_RESPONSES
)
@limiter.shared_limit(settings.rate_limit_identity_changes, scope=_CHANGES, key_func=user_rate_limit_key)
def update_identity(
    request: Request,
    response: Response,
    key: PlantKey,
    body: IdentityUpdate,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> IdentityResponse:
    """Only the fields sent. A new name does not change the address.

    404 for a picture that is no photo of this plant, whether it exists or not.

    409 `identity.text_hints` when people outside the garden may see the profile and a changed text may hold an
    address, the name of a person from the garden, a web address that is not one of the links or a term of the
    operator's list. `details` names field, hint and digest; sent back in `confirm_hints`, they keep the texts as they
    are. Creating and changing profiles has one budget for each person, 120 requests an hour.
    """
    view = service.update(
        key,
        body.sent(),
        confirm_hints=confirmed_findings(body.confirm_hints),
        tenant_key=ctx.tenant_key,
        actor=user,
    )
    return identity_to_response(view)


@router.put(
    f"{_ONE}/slug",
    response_model=IdentityResponse,
    summary="Change the address of a plant profile",
    responses=_WRITE_RESPONSES,
)
def change_identity_slug(
    request: Request,
    key: PlantKey,
    body: IdentitySlugChange,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> IdentityResponse:
    """At most three times in 30 days (429 `identity.slug_change_limit`). 409 as when creating.

    422 `identity.invalid_transition` while the operator blocks the profile.
    """
    with slug_lookup_budget(request):
        view = service.change_slug(
            key, body.public_slug, old_slug_mode=body.old_slug_mode, tenant_key=ctx.tenant_key, actor=user
        )
    return identity_to_response(view)


@router.put(
    f"{_ONE}/visibility",
    response_model=IdentityResponse,
    summary="Choose who may see a plant profile",
    responses=_WRITE_RESPONSES,
)
@limiter.shared_limit(settings.rate_limit_identity_changes, scope=_CHANGES, key_func=user_rate_limit_key)
def change_identity_visibility(
    request: Request,
    response: Response,
    key: PlantKey,
    body: IdentityVisibilityChange,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> IdentityResponse:
    """`internal` is always possible.

    Above it: 422 `identity.regulated_species` for a cannabis plant, 422 `identity.public_profiles_disabled` while
    the operator shows no profiles. 409 `identity.text_hints` as when changing a text, before more people see the
    profile. Then also the names count that the garden itself gave the species or cultivar: `scientific_name`,
    `common_name`, `cultivar`. Choosing the level the profile has asks about those that changed since.
    """
    view = service.set_visibility(
        key,
        body.visibility,
        allow_indexing=body.allow_indexing,
        confirm_hints=confirmed_findings(body.confirm_hints),
        tenant_key=ctx.tenant_key,
        actor=user,
    )
    return identity_to_response(view)


@router.get(
    f"{_ONE}/share-link",
    response_model=ShareLinkResponse,
    summary="Read the link to a plant profile",
    responses=FORBIDDEN_RESPONSE,
)
def get_identity_share_link(
    key: PlantKey,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> ShareLinkResponse:
    """For members who may change the profile: the link to an `unlisted` one holds its secret part. `url` is `null`
    while only the garden sees the profile.
    """
    link = service.share_link(key, tenant_key=ctx.tenant_key)
    return ShareLinkResponse(url=link.url, og_preview_enabled=link.og_preview_enabled)


@router.post(
    f"{_ONE}/link/rotate",
    response_model=ShareLinkResponse,
    summary="Renew the link to a plant profile",
    responses=_WRITE_RESPONSES,
)
@limiter.shared_limit(settings.rate_limit_identity_changes, scope=_CHANGES, key_func=user_rate_limit_key)
def rotate_identity_link(
    request: Request,
    response: Response,
    key: PlantKey,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> ShareLinkResponse:
    """Whoever has the old link sees nothing any more, nor the pictures.

    422 `identity.not_unlisted` for a profile with another level.
    """
    link = service.rotate_link(key, tenant_key=ctx.tenant_key, actor=user)
    return ShareLinkResponse(url=link.url, og_preview_enabled=link.og_preview_enabled)


@router.post(
    f"{_ONE}/status",
    response_model=IdentityResponse,
    summary="Pause, resume or archive a plant profile",
    responses=_WRITE_RESPONSES,
)
def change_identity_status(
    key: PlantKey,
    body: IdentityStatusChange,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> IdentityResponse:
    """422 `identity.invalid_transition` for a step that does not exist, e.g. out of a block by the operator."""
    return identity_to_response(service.set_status(key, body.status, tenant_key=ctx.tenant_key, actor=user))


@router.delete(
    _ONE,
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete the profile of a plant for good",
    responses={**CONFLICT_RESPONSE, **STEP_UP_RESPONSES},
)
def delete_identity(
    key: PlantKey,
    body: IdentityDelete,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.DELETE)),
    user: User = Depends(get_current_user),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: PlantIdentityService = Depends(get_plant_identity_service),
) -> None:
    """Leads only, confirmed by the typed address (422 `identity.confirm_slug_mismatch`) and a step-up. In light
    mode, where nobody signs in, the typed address is enough.

    Its addresses stay blocked for at least 90 days. The plant can have a new profile at once, at another address. A
    profile the operator blocked can be deleted too; a new one of the same plant is blocked again.
    """
    service.delete(
        key,
        confirm_slug=body.confirm_slug,
        tenant_key=ctx.tenant_key,
        requester=user,
        current_password=body.current_password,
        step_up_code=body.step_up_code,
        step_up_token=body.step_up_token,
        authenticated_with_api_key=via_api_key,
        client_ip=client_ip,
    )
