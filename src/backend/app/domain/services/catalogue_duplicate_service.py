"""The platform admin resolves shared catalogue rows that carry one name (F-55, #3393).

Nothing is resolved automatically: a start leaves existing duplicates alone, and the platform admin decides per row -
another name, or removal where the row has no name of its own. The service refuses everybody else.
"""

from __future__ import annotations

import structlog

from app.common.enums import SharedCatalogue
from app.common.exceptions import ValidationError
from app.domain.engines.catalogue_identity import NATURAL_KEYS
from app.domain.interfaces.catalogue_duplicate_repository import ICatalogueDuplicateRepository
from app.domain.models.catalogue_duplicate import CatalogueDuplicateGroup
from app.domain.services.catalogue_authorization import require_platform_admin_for_global_catalogue

logger = structlog.get_logger(__name__)


class CatalogueDuplicateService:
    def __init__(self, repo: ICatalogueDuplicateRepository) -> None:
        self._repo = repo

    def list_groups(self, *, is_platform_admin: bool) -> list[CatalogueDuplicateGroup]:
        """The shared rows that carry one name, per catalogue."""
        require_platform_admin_for_global_catalogue(is_platform_admin=is_platform_admin, entity="catalogue duplicates")
        return self._repo.list_groups()

    def rename(self, catalogue: SharedCatalogue, key: str, name: str, *, is_platform_admin: bool) -> None:
        """Give a shared row another name (409 for a taken one). Works for any shared row, duplicated or not."""
        _require_admin(catalogue, is_platform_admin=is_platform_admin)
        if NATURAL_KEYS[catalogue].resolved_by != "rename":
            raise ValidationError("An entry of this catalogue has no name of its own; remove the duplicate instead.")
        stripped = name.strip()
        if not stripped:
            raise ValidationError("The name must not be blank.")
        self._repo.rename(catalogue, key, stripped)
        logger.info("shared_catalogue_row_renamed", catalogue=catalogue.value, key=key)

    def remove(self, catalogue: SharedCatalogue, key: str, *, is_platform_admin: bool) -> None:
        """Remove one of several shared rows of a name, if no garden refers to it."""
        _require_admin(catalogue, is_platform_admin=is_platform_admin)
        if NATURAL_KEYS[catalogue].resolved_by != "remove":
            raise ValidationError("An entry of this catalogue is resolved by another name, not by removing it.")
        self._repo.remove(catalogue, key)
        logger.info("shared_catalogue_row_removed", catalogue=catalogue.value, key=key)


def _require_admin(catalogue: SharedCatalogue, *, is_platform_admin: bool) -> None:
    name: str = catalogue.value
    require_platform_admin_for_global_catalogue(is_platform_admin=is_platform_admin, entity=name.replace("_", " "))
