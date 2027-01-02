"""REQ-055 §23.6 (F-42) — public plant profiles. No sign-in, no cookie, and no garden in the path.

Every "no" is one answer (PS-SEC-010): same status, same bytes, same headers, whatever the reason.
"""

from __future__ import annotations

import hashlib
from collections.abc import Collection
from typing import Annotated, Literal
from urllib.parse import urlencode

from anyio import CapacityLimiter, to_thread
from anyio.lowlevel import RunVar
from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from app.api.v1.attachments.response_headers import if_none_match_hits
from app.api.v1.public_plants.limits import may_read, spend_public_read, spend_report
from app.api.v1.public_plants.schemas import (
    ProfileReportAccepted,
    ProfileReportCreate,
    PublicPlantEventsResponse,
    PublicPlantResponse,
)
from app.api.v1.public_plants.shell import APP_MARKER, SHELL_CSP, shell_page
from app.common.dependencies import get_public_profile_service
from app.common.exceptions import ReportsUnavailableError
from app.common.locale import DEFAULT_LOCALE, normalize_locale
from app.common.types import PlantIdentityKey, TenantKey
from app.config.settings import settings
from app.domain.models.public_projection import PUBLIC_EVENT_CURSOR_PATTERN, PublicPage
from app.domain.services.public_profile_service import ProfileReport, PublicProfileService
from app.observability.plant_event_metrics import record_uncounted_view

router = APIRouter(prefix="/public/plants", tags=["public-plants"])
#: Beside the API, at the address people share.
page_router = APIRouter(prefix="/p", include_in_schema=False)

Address = Annotated[
    str, Path(description="The address of the profile; `{slug}~{secret}` for one that only people with the link see.")
]
Secret = Annotated[
    str | None, Query(alias="t", description="The secret part of the link, when it is not in the address.")
]

#: How many looks at profiles are counted at once in this process, and how many may wait for that; one more is dropped.
_VIEWS_AT_ONCE = 2
_MAX_WAITING_VIEWS = 200
#: A limiter belongs to one event loop.
_view_queue_of_loop: RunVar[_ViewQueue] = RunVar("_view_queue_of_loop")

#: Left out of the answer unless there is one.
_EXTRAS = ("year_review", "before_after")
_NOINDEX = {"X-Robots-Tag": "noindex"}
_NO_REFERRER = {"Referrer-Policy": "no-referrer"}
#: Of every "no". Not stored, so that a profile somebody has just shared is there at once.
_NOT_FOUND_HEADERS = {**_NO_REFERRER, **_NOINDEX, "Cache-Control": "no-store"}
_NOT_FOUND = {"error_code": "public_profile.not_found", "message": "There is no such profile, or it is not public."}
_SHELL_HEADERS = {"Content-Security-Policy": SHELL_CSP, "Vary": "Accept, Accept-Language"}

_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {
        "description": "`public_profile.not_found`, the same bytes for every reason.",
        "content": {"application/json": {"example": _NOT_FOUND}},
    },
    429: {"description": "`public.rate_limited`, whether the profile exists or not."},
}


@router.head("/{address}", include_in_schema=False, dependencies=[Depends(spend_public_read)])
@router.get(
    "/{address}",
    response_model=PublicPlantResponse,
    summary="Show a public plant profile",
    responses={
        **_RESPONSES,
        301: {"description": "An earlier address of a profile that can be seen: `Location` is the current one."},
        304: {"description": "Unchanged since the `ETag` in `If-None-Match`."},
    },
    dependencies=[Depends(spend_public_read)],
)
def get_public_plant(
    request: Request,
    address: Address,
    background_tasks: BackgroundTasks,
    t: Secret = None,
    service: PublicProfileService = Depends(get_public_profile_service),
) -> Response:
    """The profile as its garden released it, field by field from an allowlist.

    `year_review` (the last whole year) and `before_after` are there only when the garden switched them on, the
    profile is active and there is something to tell; otherwise the answer does not have the field.

    Each answer with the profile, also a 304, adds one to a number per profile and day that only its garden reads.
    Nothing about the request is stored for it, and no cookie is set.

    404 `public_profile.not_found` in every other case: an unknown address, a profile only its garden sees, one the
    operator blocks, a deleted one, one of a cannabis plant, a wrong secret part, and every profile of an installation
    that shows none.
    """
    shown = service.profile(*_parts(address, t))
    if shown is None:
        return _not_found()
    page = shown.page
    if page.has_moved:
        return _moved(f"/api/v1/public/plants/{page.address}", page)
    if shown.counted is not None and request.method == "GET":
        background_tasks.add_task(_count_view, service, *shown.counted)
    answer = PublicPlantResponse(
        slug=page.slug,
        language=page.language,
        allow_indexing=page.is_indexable,
        can_report=settings.profile_reports_enabled(),
        shows_footer=settings.social_public_footer,
        profile=page.profile,
        year_review=shown.extras.year_review,
        before_after=shown.extras.before_after,
    )
    return _answer(request, page, answer, left_out={name for name in _EXTRAS if getattr(answer, name) is None})


@router.head("/{address}/events", include_in_schema=False, dependencies=[Depends(spend_public_read)])
@router.get(
    "/{address}/events",
    response_model=PublicPlantEventsResponse,
    summary="List what happened to a plant, as its public profile shows it",
    responses={
        **_RESPONSES,
        301: {"description": "An earlier address of a profile that can be seen: `Location` is the current one."},
        304: {"description": "Unchanged since the `ETag` in `If-None-Match`."},
    },
    dependencies=[Depends(spend_public_read)],
)
def list_public_plant_events(
    request: Request,
    address: Address,
    t: Secret = None,
    cursor: Annotated[
        str | None,
        Query(pattern=PUBLIC_EVENT_CURSOR_PATTERN, description="`next_cursor` of the previous page; opaque."),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=50, description="Maximum number of events to return (1-50).")] = 20,
    lang: Annotated[
        Literal["de", "en"] | None,
        Query(description="The language of the texts from templates; without it that of the profile."),
    ] = None,
    service: PublicProfileService = Depends(get_public_profile_service),
) -> Response:
    """Each event with a text from a template, its day and its photos. A time of day is never told, neither by a field
    nor by the order or the cursor. Of a plant with very many events the latest 1000 are listed.

    404 `public_profile.not_found` exactly when the profile itself answers it, with the same bytes. A profile without
    an event to show answers 200 with an empty list.
    """
    found = service.events(*_parts(address, t), limit=limit, cursor=cursor, language=lang)
    if found is None:
        return _not_found()
    page, events = found
    if page.has_moved:
        asked = {name: value for name, value in request.query_params.items() if name != "t"}
        query = f"?{urlencode(asked)}" if asked else ""
        return _moved(f"/api/v1/public/plants/{page.address}/events{query}", page)
    answer = PublicPlantEventsResponse(
        slug=page.slug,
        language=normalize_locale(lang or page.language) or DEFAULT_LOCALE,
        items=events.items,
        next_cursor=events.next_cursor,
    )
    return _answer(request, page, answer)


@router.head("/{address}/{more:path}", include_in_schema=False, dependencies=[Depends(spend_public_read)])
@router.get("/{address}/{more:path}", include_in_schema=False, dependencies=[Depends(spend_public_read)])
def refuse_longer_address() -> Response:
    """Also an address with a slash at its end, which the framework would redirect: to ``http://``, with the secret
    part, and to the ``Host`` the client named."""
    return _not_found()


@router.post(
    "/{address}/report",
    response_model=ProfileReportAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Report a public plant profile to the operator",
    responses={
        429: {"description": "`public.report_limited`: 5 a day for each sender, 20 for each address, 200 in all."},
        503: {"description": "`public.reports_unavailable`: the operator takes no reports."},
    },
)
def report_public_plant(
    request: Request,
    response: Response,
    address: Address,
    body: ProfileReportCreate,
    background_tasks: BackgroundTasks,
    service: PublicProfileService = Depends(get_public_profile_service),
) -> ProfileReportAccepted:
    """A plain text mail to the operator. 202 for every address, whether there is a profile or not.

    A mail is sent only when the sender can see the profile: it is public, or the address holds its secret part.
    Nothing about the sender is stored.
    """
    response.headers.update({**_NO_REFERRER, "Cache-Control": "no-store"})
    # The mail goes out after the answer. On a kept connection the next request would wait for it, and tell by that
    # whether there is a profile.
    response.headers["Connection"] = "close"
    if not settings.profile_reports_enabled():
        raise ReportsUnavailableError
    slug, token = _parts(address, None)
    spend_report(request, slug)
    report = ProfileReport(reason=body.reason, message=body.message, post_url=body.post_url)
    background_tasks.add_task(service.deliver_report, slug, token, report)
    return ProfileReportAccepted()


@page_router.head("/{address}")
@page_router.get("/{address}")
def get_public_page(
    request: Request, address: Address, service: PublicProfileService = Depends(get_public_profile_service)
) -> Response:
    """What a messenger reads for its link preview; a browser goes on into the app (``shell.py``)."""
    if not may_read(request):
        return _no_page(request, status.HTTP_429_TOO_MANY_REQUESTS)
    page = service.page(*_parts(address, None))
    if page is None:
        return _no_page(request, status.HTTP_404_NOT_FOUND)
    if page.has_moved:
        return _moved(f"/p/{page.address}", page)
    return _shell(page, status.HTTP_200_OK, _page_headers(page), leads_on=APP_MARKER not in request.query_params)


@page_router.head("/{address}/{more:path}")
@page_router.get("/{address}/{more:path}")
def refuse_longer_page(request: Request) -> Response:
    """Like :func:`refuse_longer_address`."""
    return _no_page(request, status.HTTP_404_NOT_FOUND if may_read(request) else status.HTTP_429_TOO_MANY_REQUESTS)


class _ViewQueue:
    """The looks one event loop still has to count."""

    def __init__(self) -> None:
        self.limiter = CapacityLimiter(_VIEWS_AT_ONCE)
        self.length = 0


def _view_queue() -> _ViewQueue:
    try:
        return _view_queue_of_loop.get()
    except LookupError:
        queue = _ViewQueue()
        _view_queue_of_loop.set(queue)
        return queue


def _count_now(service: PublicProfileService, identity_key: PlantIdentityKey, tenant_key: TenantKey) -> None:
    if not service.count_view(identity_key, tenant_key):
        record_uncounted_view()


async def _count_view(service: PublicProfileService, identity_key: PlantIdentityKey, tenant_key: TenantKey) -> None:
    """Counting may wait for a lock, so it has threads of its own and takes none that answer requests."""
    queue = _view_queue()
    if queue.length >= _VIEWS_AT_ONCE + _MAX_WAITING_VIEWS:
        record_uncounted_view()
        return
    queue.length += 1
    try:
        await to_thread.run_sync(_count_now, service, identity_key, tenant_key, limiter=queue.limiter)
    finally:
        queue.length -= 1


def _answer(request: Request, page: PublicPage, answer: BaseModel, left_out: Collection[str] = ()) -> Response:
    body = answer.model_dump_json(exclude=set(left_out)).encode()
    etag = f'"{hashlib.sha256(b"%d:" % page.publication_epoch + body).hexdigest()[:32]}"'
    headers = {**_page_headers(page), "ETag": etag}
    if if_none_match_hits(request.headers.get("if-none-match"), etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def _not_found() -> Response:
    return JSONResponse(_NOT_FOUND, status_code=status.HTTP_404_NOT_FOUND, headers=_NOT_FOUND_HEADERS)


def _no_page(request: Request, status_code: int) -> Response:
    return _shell(None, status_code, _NOT_FOUND_HEADERS, leads_on=APP_MARKER not in request.query_params)


def _shell(page: PublicPage | None, status_code: int, headers: dict[str, str], *, leads_on: bool) -> Response:
    return HTMLResponse(
        shell_page(page, app_base_url=settings.app_base_url, leads_on=leads_on),
        status_code=status_code,
        headers={**headers, **_SHELL_HEADERS},
    )


def _parts(address: str, token: str | None) -> tuple[str, str | None]:
    slug, _, secret = address.partition("~")
    return slug, secret or token


def _moved(location: str, page: PublicPage) -> Response:
    return RedirectResponse(location, status_code=status.HTTP_301_MOVED_PERMANENTLY, headers=_page_headers(page))


def _page_headers(page: PublicPage) -> dict[str, str]:
    """No shared cache keeps a page (``s-maxage=0``), and nothing keeps one behind a link that can be renewed."""
    cache = {"Cache-Control": "public, max-age=60, s-maxage=0"}
    if page.token is not None:
        cache = {"Cache-Control": "private, no-cache"}
    return {**_NO_REFERRER, **({} if page.is_indexable else _NOINDEX), **cache}
