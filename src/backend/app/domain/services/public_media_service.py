"""Pictures of public plant profiles for visitors without an account (REQ-055 §17.2; F-41)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import structlog
from pydantic import ValidationError

from app.common.exceptions import NotFoundError, PublicMediaNotFoundError
from app.common.log_privacy import log_tenant, loggable_error
from app.domain.models.attachment import Attachment
from app.domain.services.attachment_service import AttachmentService
from app.domain.services.plant_profile_event_service import PlantProfileEventService

logger = structlog.get_logger(__name__)


class PublicMediaService:
    def __init__(self, profile_events: PlantProfileEventService, attachments: AttachmentService) -> None:
        self._profile_events = profile_events
        self._attachments = attachments

    async def open_picture(self, address: str) -> AsyncIterator[bytes]:
        """The finished rendition behind a public address. Never the original, and a missing one is not ordered here:
        a visitor must not be able to start work in the garden.

        Raises:
            PublicMediaNotFoundError: in every other case, whatever the reason.
        """
        photo: Attachment | None = None
        try:
            found = await asyncio.to_thread(self._profile_events.public_picture, address)
            if found is not None:
                photo, size = found
                return await self._attachments.open_thumbnail_stream(photo, size)
        except NotFoundError:
            pass
        except Exception as exc:  # noqa: BLE001 - another answer would tell a stranger that the picture exists
            # A record that cannot be read is quoted in the text of its error.
            error = type(exc).__name__ if isinstance(exc, ValidationError) else loggable_error(exc)
            tenant_key = photo.tenant_key if photo else None
            logger.warning("public_media_unreadable", tenant=log_tenant(tenant_key), error=error)
        raise PublicMediaNotFoundError
