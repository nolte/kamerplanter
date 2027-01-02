"""What Kamerplanter identifies itself with at each server (REQ-055 PS-MAS-012, PS-SEC-003, PS-SEC-039; F-46).

The registrations belong to the operator, not to a garden. Nothing here hands a secret out.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from app.common.datetimes import now_utc
from app.common.social_instance import SocialInstanceRules
from app.common.types import SocialProviderAppKey
from app.domain.engines.social_secret_engine import SocialSecretEngine
from app.domain.interfaces.social_connection_repository import ISocialConnectionRepository
from app.domain.models.social_connection import SocialProviderApp


@dataclass(frozen=True)
class RegisteredApp:
    """What a server answered to a registration."""

    client_id: str
    client_secret: str = field(repr=False)
    redirect_uri: str
    scopes: Sequence[str]


class SocialProviderAppService:
    def __init__(
        self, repo: ISocialConnectionRepository, secrets: SocialSecretEngine, rules: SocialInstanceRules
    ) -> None:
        self._repo = repo
        self._secrets = secrets
        self._rules = rules

    def current(self, provider_key: str, instance: str) -> SocialProviderApp | None:
        """The registration a new connection is made with."""
        return self._repo.latest_app(provider_key, self._rules.domain(instance))

    def register(
        self, provider_key: str, instance: str, ask: Callable[[SocialProviderAppKey], RegisteredApp]
    ) -> SocialProviderApp:
        """Register anew at a server. The earlier registration stays for the connections made with it.

        ``ask`` gets the key the registration will have, which is part of the address people come back to. It is
        called without a lock; of two at the same time the second fails with ``DuplicateError``.
        """
        domain = self._rules.require_reachable(instance)
        before = self._repo.latest_app(provider_key, domain)
        version = before.app_version + 1 if before is not None else 1
        key = f"spa_{provider_key}_{domain}_{version}"
        answer = ask(key)
        now = now_utc()
        app = SocialProviderApp(
            key=key,
            provider_key=provider_key,
            instance_domain=domain,
            app_version=version,
            redirect_uri=answer.redirect_uri,
            client_id=answer.client_id,
            client_secret_encrypted=self._secrets.encrypt(answer.client_secret),
            scopes=list(answer.scopes),
            created_at=now,
            updated_at=now,
        )
        self._repo.add_app(app)
        return app
