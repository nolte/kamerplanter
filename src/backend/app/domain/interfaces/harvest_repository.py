from abc import abstractmethod

from app.common.types import HarvestBatchKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.harvest import (
    HarvestBatch,
    HarvestIndicator,
    HarvestObservation,
    QualityAssessment,
    YieldMetric,
)


class IHarvestRepository(IStoredOwner):
    @abstractmethod
    def get_all_indicators(self, offset: int = 0, limit: int = 50) -> tuple[list[HarvestIndicator], int]: ...

    @abstractmethod
    def list_indicators_window(self, offset: int = 0, limit: int = 50) -> list[HarvestIndicator]:
        """The page of :meth:`get_all_indicators` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def create_indicator(self, indicator: HarvestIndicator) -> HarvestIndicator: ...

    @abstractmethod
    def get_indicators_for_species(self, species_key: str) -> list[HarvestIndicator]: ...

    @abstractmethod
    def create_observation(self, observation: HarvestObservation, *, tenant_key: str) -> HarvestObservation:
        """Record an observation about a plant of ``tenant_key`` (#948)."""
        ...

    @abstractmethod
    def get_observations_for_plant(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> tuple[list[HarvestObservation], int]:
        """Return a plant's observations and their total, both scoped to ``tenant_key`` (#927)."""
        ...

    @abstractmethod
    def get_observations_for_plant_window(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[HarvestObservation]:
        """The page of :meth:`get_observations_for_plant` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_latest_observations_by_indicator(self, plant_key: str, *, tenant_key: str) -> list[HarvestObservation]:
        """Return the newest observation per indicator, scoped to ``tenant_key`` (#927)."""
        ...

    @abstractmethod
    def get_all_batches(
        self, offset: int = 0, limit: int = 50, *, tenant_key: str
    ) -> tuple[list[HarvestBatch], int]: ...

    @abstractmethod
    def list_batches_window(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> list[HarvestBatch]:
        """The page of :meth:`get_all_batches` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_batch_by_key(self, key: HarvestBatchKey) -> HarvestBatch | None: ...

    @abstractmethod
    def get_batch_or_raise(self, key: HarvestBatchKey) -> HarvestBatch: ...

    @abstractmethod
    def create_batch(self, batch: HarvestBatch) -> HarvestBatch: ...

    @abstractmethod
    def batch_id_exists(self, batch_id: str, *, tenant_key: str) -> bool: ...

    @abstractmethod
    def update_batch(self, key: HarvestBatchKey, batch: HarvestBatch) -> HarvestBatch: ...

    @abstractmethod
    def create_quality_assessment(self, assessment: QualityAssessment) -> QualityAssessment: ...

    @abstractmethod
    def get_quality_for_batch(self, batch_key: HarvestBatchKey) -> QualityAssessment | None: ...

    @abstractmethod
    def create_yield_metric(self, metric: YieldMetric) -> YieldMetric: ...

    @abstractmethod
    def get_yield_for_batch(self, batch_key: HarvestBatchKey) -> YieldMetric | None: ...

    @abstractmethod
    def get_yield_statistics_for_species(self, species_key: str, days_back: int = 365, *, tenant_key: str) -> dict: ...
