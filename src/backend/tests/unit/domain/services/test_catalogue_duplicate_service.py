"""F-55 acceptance-6: the service itself refuses everybody but the platform admin, whichever route calls it."""

from __future__ import annotations

from unittest.mock import create_autospec

import pytest

from app.common.enums import SharedCatalogue
from app.common.exceptions import ForbiddenError, ValidationError
from app.domain.interfaces.catalogue_duplicate_repository import ICatalogueDuplicateRepository
from app.domain.services.catalogue_duplicate_service import CatalogueDuplicateService


def test_only_the_platform_admin_sees_the_list() -> None:
    repo = create_autospec(ICatalogueDuplicateRepository, instance=True)

    with pytest.raises(ForbiddenError):
        CatalogueDuplicateService(repo).list_groups(is_platform_admin=False)

    repo.list_groups.assert_not_called()


def test_only_the_platform_admin_changes_a_shared_row() -> None:
    repo = create_autospec(ICatalogueDuplicateRepository, instance=True)
    service = CatalogueDuplicateService(repo)

    with pytest.raises(ForbiddenError):
        service.rename(SharedCatalogue.NUTRIENT_PLANS, "p1", "Neu", is_platform_admin=False)
    with pytest.raises(ForbiddenError):
        service.remove(SharedCatalogue.LIFECYCLE_CONFIGS, "l1", is_platform_admin=False)

    repo.rename.assert_not_called()
    repo.remove.assert_not_called()


def test_a_blank_name_is_refused_and_a_name_is_trimmed() -> None:
    repo = create_autospec(ICatalogueDuplicateRepository, instance=True)
    service = CatalogueDuplicateService(repo)

    with pytest.raises(ValidationError):
        service.rename(SharedCatalogue.NUTRIENT_PLANS, "p1", "  ", is_platform_admin=True)
    service.rename(SharedCatalogue.NUTRIENT_PLANS, "p1", " Neu ", is_platform_admin=True)

    repo.rename.assert_called_once_with(SharedCatalogue.NUTRIENT_PLANS, "p1", "Neu")
