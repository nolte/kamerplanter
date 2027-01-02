"""Linked accounts of the gardens of ``plant_identity_world``, over the real services and a real ArangoDB (F-46)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from arango.database import StandardDatabase
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.social.router import router
from app.common.auth import get_authenticated_with_api_key, get_current_tenant, get_current_user
from app.common.dependencies import get_social_connection_service
from app.common.enums import SocialConnectionScope, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.common.social_instance import SocialInstanceRules
from app.data_access.arango import collections as col
from app.data_access.arango.membership_repository import ArangoMembershipRepository
from app.data_access.arango.social_connection_repository import ArangoSocialConnectionRepository
from app.domain.engines.social_secret_engine import SocialSecretEngine
from app.domain.models.social_connection import SocialAccount, SocialConnection, SocialProviderApp
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.social_connection_service import SocialConnectionService
from app.domain.services.social_provider_app_service import RegisteredApp, SocialProviderAppService
from tests.support.plant_identity_world import A, B, lay_out, put, service_over
from tests.support.social_provider import FakeSocialProvider
from tests.support.step_up import PassedStepUpVerifier

TOKEN = "the-permission-of-the-account"
CLIENT_SECRET = "the-secret-of-the-registration"
DOMAIN = "plants.example"
SPOILED = "http://spoiled.example"
KEY = Fernet.generate_key().decode()
IDENTITY, TENANT = SocialConnectionScope.IDENTITY, SocialConnectionScope.TENANT

#: Who is what in garden A; ``stranger`` leads garden B, and ``technician`` looks after the technology of A.
PEOPLE = {
    "lead": (A, TenantRole.LEAD, []),
    "grower": (A, TenantRole.GROWER, []),
    "other-grower": (A, TenantRole.GROWER, []),
    "viewer": (A, TenantRole.VIEWER, []),
    "technician": (A, TenantRole.VIEWER, ["technical"]),
    "stranger": (B, TenantRole.LEAD, []),
}


def person(key: str) -> User:
    return User(_key=key, email=f"{key}@example.org", display_name=key, locale="de")


class _Rules(SocialInstanceRules):
    """The names of these tests have no address anywhere; ``test_social_instance.py`` tests that part."""

    def require_reachable(self, instance: str) -> str:
        return self.domain(instance)


class SocialWorld:
    """Profiles of ``p1`` and ``p2`` in garden A and of ``b1`` in garden B, and one registration at ``DOMAIN``."""

    def __init__(self, db: StandardDatabase) -> None:
        self.db = db
        self.repo = ArangoSocialConnectionRepository(db)
        self.provider = FakeSocialProvider()
        self.step_up: Any = PassedStepUpVerifier()
        self.secrets = SocialSecretEngine(KEY)
        self.rules = _Rules()
        self.revoke_seconds = 5.0
        self.identities = {
            plant: db.collection(col.PLANT_IDENTITIES).find({"plant_instance_key": plant}).next()["_key"]
            for plant in ("p1", "p2", "b1")
        }
        self.app = self.register()

    @classmethod
    def lay_out(cls, db: StandardDatabase) -> SocialWorld:
        lay_out(db)
        for name in (col.SOCIAL_CONNECTIONS, col.SOCIAL_PROVIDER_APPS):
            db.collection(name).truncate()
        profiles = service_over(db)
        for plant, tenant, creator in (("p1", A, "lead"), ("p2", A, "lead"), ("b1", B, "stranger")):
            profiles.create(plant, {"public_slug": f"mona-{plant}"}, tenant_key=tenant, actor=person(creator))
        db.collection(col.SOCIAL_AUDIT_EVENTS).truncate()
        for key, (tenant, role, scopes) in PEOPLE.items():
            put(db, col.USERS, _key=key, email=f"{key}@example.org", display_name=key)
            put(
                db,
                col.MEMBERSHIPS,
                _key=f"{tenant}-{key}",
                user_key=key,
                tenant_key=tenant,
                role=role.value,
                admin_scopes=scopes,
                is_active=True,
            )
        return cls(db)

    @property
    def service(self) -> SocialConnectionService:
        return SocialConnectionService(
            self.repo,
            ArangoMembershipRepository(self.db),
            self.step_up,
            self.secrets,
            self.rules,
            {"fake": self.provider},
            revoke_seconds=self.revoke_seconds,
            revoke_many_seconds=self.revoke_seconds,
        )

    def register(self, secret: str = CLIENT_SECRET, *, domain: str = DOMAIN) -> SocialProviderApp:
        apps = SocialProviderAppService(self.repo, self.secrets, self.rules)
        return apps.register(
            "fake",
            domain,
            lambda key: RegisteredApp(f"id-of-{key}", secret, f"https://kp.example/callback/{key}", ["read:accounts"]),
        )

    def link(
        self,
        plant: str | None = "p1",
        *,
        by: str = "grower",
        tenant: str = A,
        token: str = TOKEN,
        active: bool = True,
        app: SocialProviderApp | None = None,
    ) -> SocialConnection:
        """An account of ``plant``, or of the whole garden; ``active`` as after its confirmation (F-47)."""
        app = app or self.app
        account = SocialAccount(
            external_id="1",
            username="mona",
            acct=f"mona@{app.instance_domain}",
            display_name="Mona",
            verified_at="2027-01-02T10:00Z",
        )
        connection = self.service.link(
            app,
            account,
            scope=TENANT if plant is None else IDENTITY,
            identity_key=None if plant is None else self.identities[plant],
            token=token,
            granted_scopes=["read:accounts"],
            tenant_key=tenant,
            actor=person(by),
        )
        if active:
            self.set_status(connection.key, "active")
        return connection

    def set_status(self, key: str | None, status: str, reason: str | None = None) -> None:
        self.db.collection(col.SOCIAL_CONNECTIONS).update(
            {"_key": key, "status": status, "status_reason": reason}, keep_none=False
        )

    def damage(self, key: str | None) -> None:
        """As a later version, or a hand in the database, may leave it: the document is not a connection any more."""
        self.db.collection(col.SOCIAL_CONNECTIONS).update({"_key": key, "account": {"url": SPOILED}}, merge=False)

    def stored(self, key: str | None) -> dict[str, Any] | None:
        return self.db.collection(col.SOCIAL_CONNECTIONS).get(key)

    def client(self, who: str, *, api_key: bool = False) -> Callable[..., Any]:
        """``who`` in the own garden over HTTP: ``call("GET", "/connections")``."""
        tenant, role, scopes = PEOPLE[who]
        app = FastAPI()
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
        app.add_exception_handler(KamerplanterError, app_error_handler)
        app.dependency_overrides[get_current_user] = lambda: person(who)
        app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
            tenant_key=tenant, tenant_slug=tenant, user_key=who, role=role, admin_scopes=scopes
        )
        app.dependency_overrides[get_authenticated_with_api_key] = lambda: api_key
        app.dependency_overrides[get_social_connection_service] = lambda: self.service
        http = TestClient(app)

        def call(method: str, path: str, **body: Any) -> Any:
            return http.request(method, f"/api/v1/t/a/social{path}", **({} if method == "GET" else {"json": body}))

        return call
