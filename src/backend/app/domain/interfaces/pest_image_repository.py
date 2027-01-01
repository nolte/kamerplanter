"""REQ-010 — repository interface for ``pest_image_contributions``."""

from abc import abstractmethod

from app.common.enums import PestImageStatus
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.pest_image import PestImageContribution


class IPestImageRepository(IStoredOwner):
    """Persistence boundary for user-contributed pest reference images.

    Tenant-scoped reads/deletes (``get`` / ``list_for_pest`` / ``delete``)
    enforce the per-tenant gallery: a contribution is only ever returned or
    removed for its owning ``tenant_key``. Cross-tenant methods
    (``list_all_for_pest`` / ``get_by_key`` / ``set_status``) are for platform-
    admin moderation and the global promoted-image content endpoint and must
    never be exposed behind a tenant gate.
    """

    def stored_status(self, key: str) -> str | None:
        """The ``status`` stored on the contribution ``key``, also on one that cannot be read; ``None`` if absent."""
        return None

    @abstractmethod
    def create(self, contribution: PestImageContribution) -> PestImageContribution:
        """Persist a new contribution and return it with its assigned key."""

    @abstractmethod
    def get(self, key: str, *, tenant_key: str) -> PestImageContribution | None:
        """Return the contribution in ``tenant_key``, or ``None`` if absent/foreign."""

    @abstractmethod
    def list_for_pest(
        self, *, tenant_key: str, pest_key: str, include_inactive: bool = False
    ) -> list[PestImageContribution]:
        """Return the tenant's contributions for a pest, newest first.

        ``include_inactive=False`` (default) hides deselected images (treating a
        missing ``is_active`` field as active); ``True`` returns them too (admin
        curation view).
        """

    @abstractmethod
    def list_for_tenant(self, *, tenant_key: str) -> list[PestImageContribution]:
        """Return all of a tenant's contributions (DSGVO erasure lookup)."""

    @abstractmethod
    def list_for_user(self, user_key: str) -> list[PestImageContribution]:
        """Return all contributions a user authored, across tenants (DSGVO erasure)."""

    @abstractmethod
    def get_by_key(self, key: str) -> PestImageContribution | None:
        """Return a contribution by key irrespective of tenant (moderation / global content)."""

    @abstractmethod
    def existing_keys(self, keys: list[str]) -> set[str]:
        """Return the subset of *keys* that name a contribution, irrespective of tenant.

        The pest-prototype orphan sweep (#1771) asks this for each page of keys
        the recognition index holds; a key missing from the answer names a
        prototype whose contribution document is gone.
        """

    @abstractmethod
    def list_all_for_pest(self, pest_key: str) -> list[PestImageContribution]:
        """Return *all* tenants' contributions for a pest (platform-admin moderation)."""

    @abstractmethod
    def list_promoted_for_pest(self, pest_key: str, *, include_inactive: bool = False) -> list[PestImageContribution]:
        """Return all ``PROMOTED`` contributions for a pest (cross-tenant gallery).

        ``include_inactive=False`` (default) hides deselected promoted images;
        ``True`` returns them too (admin curation view).
        """

    @abstractmethod
    def set_status(self, key: str, status: PestImageStatus, promoted_by: str | None) -> PestImageContribution | None:
        """Set a contribution's status + promotion audit (cross-tenant). ``None`` if absent."""

    @abstractmethod
    def set_active(self, key: str, is_active: bool) -> PestImageContribution | None:
        """Activate/deselect a contribution (cross-tenant curation). ``None`` if absent."""

    @abstractmethod
    def delete(self, key: str, tenant_key: str) -> bool:
        """Delete a tenant's contribution. Returns ``False`` if absent/foreign."""
