"""What a watering of a whole run confirmed with a ``client_event_id`` has stored (#3493)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ClientWatering:
    """The stored watering of a ``client_event_id``, with what its first answer said."""

    #: ``watering_events`` or ``watering_logs``: an id is taken once over both.
    collection: str
    key: str
    digest: str | None
    closed_task: bool
    #: The plants a watering with a nutrient plan has fed; 0 for a watering log, which stores no feeding.
    fed_plants: int


class IClientWateringRepository(ABC):
    @abstractmethod
    def find(self, client_event_id: str, *, tenant_key: str) -> ClientWatering | None:
        """The tenant's watering the id has stored, in either collection."""

    @abstractmethod
    def claim(self, client_event_id: str, *, tenant_key: str) -> None:
        """Take the id for the open transaction; of two that take the same one at most one commits.

        Raises:
            DuplicateError: 409 - the id has stored a watering by now.
            ClientEventDeletedError: 404 - what the id stored was deleted since.
        """
