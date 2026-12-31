"""One backfill per plant at a time, across API and workers (REQ-055 PS-SEC-037, F-26)."""

from __future__ import annotations

from abc import ABC, abstractmethod


class RunLockUnavailableError(Exception):
    """The store of the locks does not answer."""


class IPlantEventRunLock(ABC):
    """Named locks that expire. They bound work and answer 409; the unique index is what prevents a second event."""

    @abstractmethod
    def hold(self, name: str, token: str, *, seconds: int) -> bool:
        """Take ``name``, or keep it if ``token`` holds it already; ``False`` when another token does.

        Raises:
            RunLockUnavailableError: the store does not answer.
        """

    @abstractmethod
    def release(self, name: str, token: str) -> None:
        """Give ``name`` back if ``token`` holds it. Never raises: the lock expires on its own."""
