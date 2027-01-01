from abc import abstractmethod

from app.common.types import LocationKey, PlantingRunKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.succession_plan import SuccessionPlan

type SuccessionPlanKey = str


class ISuccessionPlanRepository(IStoredOwner):
    @abstractmethod
    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        tenant_key: str | None = None,
        *,
        all_tenants: bool = False,
    ) -> tuple[list[SuccessionPlan], int]: ...

    @abstractmethod
    def list_plans_window(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> list[SuccessionPlan]:
        """The page of :meth:`get_all` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_by_key(self, key: SuccessionPlanKey) -> SuccessionPlan | None: ...

    @abstractmethod
    def get_or_raise(self, key: SuccessionPlanKey) -> SuccessionPlan: ...

    @abstractmethod
    def create(self, plan: SuccessionPlan) -> SuccessionPlan: ...

    @abstractmethod
    def verify_references(self, plan: SuccessionPlan) -> None:
        """Run the owned-reference check :meth:`create` runs, without writing (dry run, #2776)."""
        ...

    @abstractmethod
    def update(self, key: SuccessionPlanKey, plan: SuccessionPlan) -> SuccessionPlan: ...

    @abstractmethod
    def delete(self, key: SuccessionPlanKey) -> bool: ...

    # ── Edge operations ───────────────────────────────────────────────

    @abstractmethod
    def link_plan_to_run(self, plan_key: SuccessionPlanKey, run_key: PlantingRunKey) -> None: ...

    @abstractmethod
    def link_plan_to_location(self, plan_key: SuccessionPlanKey, location_key: LocationKey) -> None: ...

    @abstractmethod
    def get_run_keys_for_plan(self, plan_key: SuccessionPlanKey) -> list[str]: ...
