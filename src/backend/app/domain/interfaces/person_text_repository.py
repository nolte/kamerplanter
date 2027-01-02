"""What the texts of a garden say about a person whose name is about to disappear (REQ-055 PS-SOC-072; F-44)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.common.types import TenantKey


@dataclass(frozen=True)
class TextHolder:
    """A plant event or a plant profile with the texts a public page could show of it."""

    key: str
    #: By field, every text the field can show: a name has one for each language, an event a caption for each photo.
    texts: Mapping[str, Sequence[str]]
    #: The stored ``TextFinding.answers``.
    answers: frozenset[str]


class IPersonTextRepository(ABC):
    @abstractmethod
    def texts_of_events(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        """All events of the garden that have such a text."""

    @abstractmethod
    def names_on_profiles(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        """All profiles of the garden whose plant has a species or cultivar that a garden named."""

    @abstractmethod
    def withhold_of_events(self, fields: Mapping[str, Sequence[str]], *, tenant_key: TenantKey) -> None:
        """Mark these fields, by the key of their event: whatever they say waits for a confirmation."""

    @abstractmethod
    def withhold_on_profiles(self, fields: Mapping[str, Sequence[str]], *, tenant_key: TenantKey) -> None:
        """The same for profiles."""
