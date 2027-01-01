from abc import abstractmethod
from typing import Any

from app.common.types import FertilizerKey, FertilizerStockKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.fertilizer import Fertilizer, FertilizerStock


class IFertilizerRepository(IStoredOwner):
    # ── Fertilizer CRUD ──────────────────────────────────────────────

    def stored_stock_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a stock row."""
        return None

    @abstractmethod
    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        *,
        tenant_key: str | None = None,
    ) -> tuple[list[Fertilizer], int]: ...

    @abstractmethod
    def get_all_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
    ) -> list[Fertilizer]:
        """The page of :meth:`get_all` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_by_key(self, key: FertilizerKey) -> Fertilizer | None: ...

    @abstractmethod
    def list_visible_keys(self, keys: list[str], *, tenant_key: str) -> set[str]:
        """The subset of ``keys`` naming fertilizers ``tenant_key`` may see (own ∪ global, #1713)."""

    @abstractmethod
    def get_or_raise(self, key: FertilizerKey) -> Fertilizer: ...

    @abstractmethod
    def create(self, fertilizer: Fertilizer) -> Fertilizer: ...

    @abstractmethod
    def update(self, key: FertilizerKey, fertilizer: Fertilizer) -> Fertilizer: ...

    @abstractmethod
    def delete(self, key: FertilizerKey) -> bool: ...

    # ── Stock CRUD ───────────────────────────────────────────────────

    @abstractmethod
    def create_stock(self, stock: FertilizerStock) -> FertilizerStock: ...

    @abstractmethod
    def get_stocks(self, fertilizer_key: FertilizerKey, *, tenant_key: str) -> list[FertilizerStock]: ...

    @abstractmethod
    def update_stock(self, key: FertilizerStockKey, stock: FertilizerStock) -> FertilizerStock: ...

    @abstractmethod
    def delete_stock(self, key: FertilizerStockKey) -> bool: ...

    # ── Incompatibility ──────────────────────────────────────────────

    @abstractmethod
    def add_incompatibility(
        self,
        key_a: FertilizerKey,
        key_b: FertilizerKey,
        reason: str,
        severity: str,
    ) -> dict: ...

    @abstractmethod
    def get_incompatibilities(self, key: FertilizerKey, *, tenant_key: str) -> list[dict]: ...

    @abstractmethod
    def remove_incompatibility(self, key_a: FertilizerKey, key_b: FertilizerKey) -> bool: ...

    # ── Reverse lookup ─────────────────────────────────────────────────

    @abstractmethod
    def get_nutrient_plan_usage(self, key: FertilizerKey, *, tenant_key: str) -> list[dict]: ...

    @abstractmethod
    def plans_dosing(self, key: FertilizerKey, *, tenant_key: str) -> tuple[list[str], int]:
        """``(names, others)``: the plans of ``tenant_key`` and the shared ones that dose the product, sorted by name,
        and the number of other tenants' plans that do."""
