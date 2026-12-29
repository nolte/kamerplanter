"""Persistence of the installation's own id (#3400)."""

from abc import ABC, abstractmethod


class IInstanceIdentityRepository(ABC):
    @abstractmethod
    def get_or_create(self, candidate: str) -> str:
        """The stored instance id; stores *candidate* first when there is none.

        Of several processes that start at once exactly one stores its candidate, and every
        one of them gets that id back.
        """
