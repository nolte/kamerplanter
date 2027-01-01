"""Pictures of public plant profiles for visitors without an account (REQ-055 §17.2; F-41)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import structlog

from app.common.exceptions import NotFoundError, PublicMediaNotFoundError
from app.common.log_privacy import log_tenant, loggable_error
from app.domain.services.attachment_service import AttachmentService
from app.domain.services.plant_identity_service import PlantIdentityService

logger = structlog.get_logger(__name__)


class PublicMediaService:
    def __init__(self, identities: PlantIdentityService, attachments: AttachmentService) -> None:
        self._identities = identities
        self._attachments = attachments

    async def open_picture(self, address: str) -> AsyncIterator[bytes]:
        """The finished rendition behind a public address. Never the original, and a missing one is not ordered here:
        a visitor must not be able to start work in the garden.

        Raises:
            PublicMediaNotFoundError: in every other case, whatever the reason.
        """
        found = await asyncio.to_thread(self._identities.public_picture, address)
        if found is None:
            raise PublicMediaNotFoundError
        photo, size = found
        try:
            return await self._attachments.open_thumbnail_stream(photo, size)
        except NotFoundError:
            raise PublicMediaNotFoundError from None
        except Exception as exc:  # noqa: BLE001 - another answer would tell a stranger that the picture exists
            logger.warning("public_media_unreadable", tenant=log_tenant(photo.tenant_key), error=loggable_error(exc))
            raise PublicMediaNotFoundError from None
