"""F-55 (#3393) — the platform admin sees and resolves shared catalogue entries that carry one name.

* ``GET    /admin/catalogue-duplicates`` — the entries that share a natural key, per catalogue.
* ``PATCH  /admin/catalogue-duplicates/{catalogue}/{key}`` — give a shared entry another name, nothing else.
* ``DELETE /admin/catalogue-duplicates/{catalogue}/{key}`` — remove a duplicate that has no name of its own.

Gating: ``require_platform_admin`` (light-mode-aware). A garden's own entries are never listed; a key of one
is a 404.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from app.api.v1.admin.catalogue_duplicates.schemas import CatalogueDuplicateGroupResponse, CatalogueEntryRename
from app.common.auth import get_is_platform_admin, require_platform_admin
from app.common.dependencies import get_catalogue_duplicate_service
from app.common.enums import SharedCatalogue
from app.common.openapi_responses import AUTH_CRUD_RESPONSES
from app.domain.models.user import User
from app.domain.services.catalogue_duplicate_service import CatalogueDuplicateService

router = APIRouter(
    prefix="/admin/catalogue-duplicates", tags=["admin-catalogue-duplicates"], responses=AUTH_CRUD_RESPONSES
)

Catalogue = Annotated[SharedCatalogue, Path(description="The catalogue the entry belongs to.")]
EntryKey = Annotated[str, Path(description="Document key of the shared entry.", max_length=128)]


@router.get("", response_model=list[CatalogueDuplicateGroupResponse])
def list_catalogue_duplicates(
    _user: User = Depends(require_platform_admin),
    is_platform_admin: bool = Depends(get_is_platform_admin),
    service: CatalogueDuplicateService = Depends(get_catalogue_duplicate_service),
) -> list[CatalogueDuplicateGroupResponse]:
    """The shared catalogue entries that carry one name. Platform admin only."""
    groups = service.list_groups(is_platform_admin=is_platform_admin)
    return [CatalogueDuplicateGroupResponse.model_validate(group.model_dump()) for group in groups]


@router.patch("/{catalogue}/{key}", status_code=204, response_class=Response)
def rename_catalogue_entry(
    catalogue: Catalogue,
    key: EntryKey,
    body: CatalogueEntryRename,
    _user: User = Depends(require_platform_admin),
    is_platform_admin: bool = Depends(get_is_platform_admin),
    service: CatalogueDuplicateService = Depends(get_catalogue_duplicate_service),
) -> Response:
    """Give a shared entry another name; 409 names the entry that has it already. Platform admin only.

    For cultivars, substrates (the German name), phase sequences, nutrient plans, workflow phases and task templates.
    """
    service.rename(catalogue, key, body.name, is_platform_admin=is_platform_admin)
    return Response(status_code=204)


@router.delete("/{catalogue}/{key}", status_code=204, response_class=Response)
def remove_catalogue_duplicate(
    catalogue: Catalogue,
    key: EntryKey,
    _user: User = Depends(require_platform_admin),
    is_platform_admin: bool = Depends(get_is_platform_admin),
    service: CatalogueDuplicateService = Depends(get_catalogue_duplicate_service),
) -> Response:
    """Remove a duplicated lifecycle, growth phase or sequence entry with its links. Platform admin only.

    409 when gardens refer to it (``catalogue_entry_in_use`` with their number, no names) or when it is the only one
    left (``catalogue_entry_not_duplicated``).
    A lifecycle takes its growth phases with it.
    """
    service.remove(catalogue, key, is_platform_admin=is_platform_admin)
    return Response(status_code=204)
