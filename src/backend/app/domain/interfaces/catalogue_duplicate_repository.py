"""Port of the shared catalogue rows with one name (F-55, #3393)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.common.enums import SharedCatalogue
from app.domain.models.catalogue_duplicate import CatalogueDuplicateGroup


class ICatalogueDuplicateRepository(ABC):
    @abstractmethod
    def list_groups(self) -> list[CatalogueDuplicateGroup]:
        """Every natural key more than one shared row carries, in catalogue order. No garden's row is read."""

    @abstractmethod
    def rename(self, catalogue: SharedCatalogue, key: str, name: str) -> None:
        """Give a shared row another name and change nothing else.

        Raises:
            NotFoundError: no such row, or it is a garden's.
            CatalogueDuplicateError: another shared row has the name.
        """

    @abstractmethod
    def remove(self, catalogue: SharedCatalogue, key: str) -> None:
        """Remove a shared row that has a duplicate, with what hangs on it in the catalogue and every link to it.

        Raises:
            NotFoundError: no such row, or it is a garden's.
            ResourceInUseError: it is the only one of its name, or gardens refer to it (their number, never a name).
        """
