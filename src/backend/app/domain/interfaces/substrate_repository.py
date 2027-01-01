from abc import abstractmethod

from app.common.types import BatchKey, SlotKey, SubstrateKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.substrate import Substrate, SubstrateBatch


class ISubstrateRepository(IStoredOwner):
    def stored_batch_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a substrate batch."""
        return None

    @abstractmethod
    def get_all_substrates(
        self, offset: int = 0, limit: int = 50, query: str | None = None, *, tenant_key: str | None = None
    ) -> tuple[list[Substrate], int]: ...

    @abstractmethod
    def get_substrate_by_key(self, key: SubstrateKey) -> Substrate | None: ...

    @abstractmethod
    def get_substrate_or_raise(self, key: SubstrateKey) -> Substrate: ...

    @abstractmethod
    def create_substrate(self, substrate: Substrate) -> Substrate: ...

    @abstractmethod
    def update_substrate(self, key: SubstrateKey, substrate: Substrate) -> Substrate: ...

    @abstractmethod
    def delete_substrate(self, key: SubstrateKey) -> bool: ...

    @abstractmethod
    def get_batch_by_key(self, key: BatchKey) -> SubstrateBatch | None: ...

    @abstractmethod
    def get_batch_or_raise(self, key: BatchKey) -> SubstrateBatch: ...

    @abstractmethod
    def get_batches_by_substrate(
        self, substrate_key: SubstrateKey, *, tenant_key: str | None
    ) -> list[SubstrateBatch]: ...

    @abstractmethod
    def create_batch(self, batch: SubstrateBatch) -> SubstrateBatch: ...

    @abstractmethod
    def update_batch(self, key: BatchKey, batch: SubstrateBatch) -> SubstrateBatch: ...

    @abstractmethod
    def delete_batch(self, key: BatchKey) -> bool: ...

    @abstractmethod
    def assign_batch_to_slot(self, batch_key: BatchKey, slot_key: SlotKey) -> dict: ...
