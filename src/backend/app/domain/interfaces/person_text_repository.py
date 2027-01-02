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
    #: The stored ``TextFinding.answers``, and the fields that are marked already.
    answers: frozenset[str]
    held: frozenset[str]


@dataclass(frozen=True)
class TextMark:
    """What to store on one holder: more fields that need a confirmation, and what becomes of the one for who left."""

    key: str
    fields: Sequence[str]
    answers: Sequence[str]
    withdrawn: Sequence[str]


class IPersonTextRepository(ABC):
    @abstractmethod
    def texts_of_events(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        """All events of the garden that have such a text."""

    @abstractmethod
    def texts_of_profiles(self, *, tenant_key: TenantKey) -> list[TextHolder]:
        """All profiles of the garden, with their own texts and the names a garden gave their species and cultivar."""

    @abstractmethod
    def withhold_of_events(self, marks: Sequence[TextMark], *, tenant_key: TenantKey) -> None:
        """Mark the events. In steps that each stay: after a failure the same call goes on with what is not marked."""

    @abstractmethod
    def withhold_on_profiles(self, marks: Sequence[TextMark], *, tenant_key: TenantKey) -> None:
        """The same for profiles."""
