"""The routes of a plant's profile for one member of a garden, over the real service (REQ-055 F-39, F-40)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded

from app.api.v1.auth.router import limiter
from app.api.v1.plant_identities.router import router
from app.common.auth import get_authenticated_with_api_key, get_current_tenant, get_current_user
from app.common.dependencies import get_plant_event_backfill_service, get_plant_identity_service
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.domain.engines.password_engine import PasswordEngine
from app.domain.models.tenant_context import TenantContext
from tests.support.plant_identity_world import ME, A, service_over

LEAD = TenantRole.LEAD
PASSWORD = " ".join(["correct", "horse", "battery", "staple"])
PERSON = ME.model_copy(update={"password_hash": PasswordEngine().hash_password(PASSWORD)})


class Garden:
    """One member's client. ``opened`` collects the plants whose past was asked for."""

    def __init__(
        self, db, tenant: str = A, role: TenantRole = LEAD, user=PERSON, *, api_key=False, built=None, **service: Any
    ) -> None:
        self.opened: list[tuple[str, str]] = []
        app = FastAPI()
        app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
        app.add_exception_handler(KamerplanterError, app_error_handler)
        app.add_exception_handler(RateLimitExceeded, lambda request, exc: JSONResponse({}, status_code=429))
        app.state.limiter = limiter

        def me(request: Request):
            request.state.kp_principal = (None, user)
            return user

        app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
            tenant_key=tenant, tenant_slug=tenant, user_key=user.key, role=role
        )
        app.dependency_overrides[get_current_user] = me
        app.dependency_overrides[get_authenticated_with_api_key] = lambda: api_key
        app.dependency_overrides[get_plant_identity_service] = lambda: built or service_over(db, **service)
        app.dependency_overrides[get_plant_event_backfill_service] = lambda: self
        #: For a test that needs another service behind one of the routes.
        self.overrides = app.dependency_overrides
        self._http = TestClient(app)

    def on_timeline_opened(self, plant_key: str, *, tenant_key: str) -> None:
        self.opened.append((plant_key, tenant_key))

    def call(self, method: str, plant: str, part: str = "", headers: dict[str, str] | None = None, **body: Any):
        path = f"/api/v1/t/a/plant-instances/{plant}/identity{part}"
        return self._http.request(method, path, headers=headers, **({} if method == "GET" else {"json": body}))

    def list(self, **params: Any):
        return self._http.get("/api/v1/t/a/identities", params=params)

    def suggest(self, **params: Any):
        return self._http.get("/api/v1/t/a/identities/slug-suggestions", params=params)
