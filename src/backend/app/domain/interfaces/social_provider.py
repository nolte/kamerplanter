"""The port to a service an account can be linked at (REQ-055 §14.3; F-46)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol

from app.domain.models.social_connection import SocialProviderApp


@dataclass(frozen=True)
class InstanceAnswer:
    """What a server answered; an error of its own is an answer too."""

    status_code: int
    headers: Mapping[str, str]
    content: bytes


class InstanceHttp(Protocol):
    """The one way to a server: each request is checked by the operator's rules when it connects (PS-SEC-005)."""

    def request(
        self,
        method: str,
        instance: str,
        path: str,
        *,
        headers: Mapping[str, str] | None = None,
        data: Mapping[str, Any] | None = None,
    ) -> InstanceAnswer: ...


class SocialProvider(ABC):
    """One service. Nothing outside its implementation knows how the service works or what it calls things.

    The port has what is called today. Linking (F-47) and posts (F-50) add theirs to it, and to the provider of the
    tests (``tests/support/social_provider.py``), which every later feature is checked against.
    """

    provider_key: ClassVar[str]
    #: For people.
    display_name: ClassVar[str]

    def __init__(self, http: InstanceHttp) -> None:
        self._http = http

    @abstractmethod
    def revoke(self, app: SocialProviderApp, *, client_secret: str, token: str) -> None:
        """Withdraw the permission at the server of ``app``. Returns when the server confirmed it, raises otherwise."""
