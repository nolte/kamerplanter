"""Persistence of when public plant profiles were last turned on (REQ-055 §9.5, F-42)."""

from abc import ABC, abstractmethod


class IPublicProfileSwitchRepository(ABC):
    @abstractmethod
    def current_period(self) -> str | None:
        """The period that is running, or ``None`` when the switch was last seen off or never seen."""

    @abstractmethod
    def record(self, *, enabled: bool, new_period: str) -> None:
        """Store how the switch stands. Seen on after off, or for the first time, it starts ``new_period``.

        Of several processes that start at once one starts the period and the others keep it.
        """
