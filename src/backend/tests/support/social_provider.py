"""The service every test of linked accounts runs against (REQ-055 PS-AP-010). It is in no image: only here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.domain.interfaces.social_provider import SocialProvider
from app.domain.models.social_connection import SocialProviderApp


@dataclass(frozen=True)
class Withdrawal:
    instance: str
    client_id: str
    client_secret: str
    token: str


class FakeSocialProvider(SocialProvider):
    """Keeps what it was asked; ``when_asked`` runs first and may raise or hang."""

    provider_key = "fake"
    display_name = "A service of the tests"

    def __init__(self, when_asked: Callable[[], object] = lambda: None) -> None:
        self.withdrawn: list[Withdrawal] = []
        self.when_asked = when_asked

    def revoke(self, app: SocialProviderApp, *, client_secret: str, token: str) -> None:
        self.withdrawn.append(Withdrawal(app.instance_domain, app.client_id, client_secret, token))
        self.when_asked()
