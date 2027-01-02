"""REQ-055 §17.2 (F-41) — pictures of public plant profiles. No sign-in and no garden in the path."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi.responses import StreamingResponse

from app.api.v1.attachments.response_headers import harden_download_headers
from app.api.v1.public_plants.limits import spend_public_picture
from app.common.dependencies import get_public_media_service
from app.common.exceptions import PublicMediaNotFoundError
from app.common.openapi_responses import NOT_FOUND_RESPONSE
from app.domain.engines.storage.thumbnail_generator import THUMBNAIL_MIME_TYPE
from app.domain.services.public_media_service import PublicMediaService

router = APIRouter(prefix="/public/media", tags=["public-media"], responses=NOT_FOUND_RESPONSE)

#: PS-PRI-014: how long a picture may be shown after its profile was withdrawn.
_CACHE_CONTROL = "public, max-age=300"


@router.head(
    "/{opaque}", include_in_schema=False, dependencies=[Depends(spend_public_picture)]
)  # the server leaves out the body
@router.get(
    "/{opaque}",
    dependencies=[Depends(spend_public_picture)],
    response_class=StreamingResponse,
    summary="Show a picture of a public plant profile",
    responses={200: {"description": "The picture, without capture data.", "content": {THUMBNAIL_MIME_TYPE: {}}}},
)
async def get_public_picture(
    opaque: Annotated[str, Path(description="From `avatar_url` or `header_url` of a public profile.")],
    service: PublicMediaService = Depends(get_public_media_service),
) -> StreamingResponse:
    """The address works as long as the profile shows this picture, and says nothing about garden or plant.

    404 `public_media.not_found` in every other case, without the reason. 429
    `public.rate_limited`: by default 600 requests a minute for each sender, whatever they ask for. Pages have their own
    budget.
    """
    stream = await service.open_picture(opaque)
    headers = harden_download_headers(
        {"Cache-Control": _CACHE_CONTROL, "X-Robots-Tag": "noindex"},
        mime_type=THUMBNAIL_MIME_TYPE,
        requested_disposition="inline",
    )
    return StreamingResponse(stream, media_type=THUMBNAIL_MIME_TYPE, headers=headers)


@router.head("/{opaque}/{more:path}", include_in_schema=False, dependencies=[Depends(spend_public_picture)])
@router.get("/{opaque}/{more:path}", include_in_schema=False, dependencies=[Depends(spend_public_picture)])
def refuse_longer_address() -> None:
    """Also an address with a slash at its end, which the framework would redirect to the ``Host`` the client named."""
    raise PublicMediaNotFoundError
